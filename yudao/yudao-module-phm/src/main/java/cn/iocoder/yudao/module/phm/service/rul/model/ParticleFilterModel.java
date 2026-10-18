package cn.iocoder.yudao.module.phm.service.rul.model;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Random;

/**
 * 粒子滤波（SIR）剩余寿命预测模型（Java 内置版）。
 *
 * <h2>1. 状态空间模型</h2>
 * 状态向量 {@code s_k = [x_k, μ_k]ᵀ}（退化量 + 退化速率）：
 * <pre>
 *   状态方程： x_k = x_{k-1} + μ_{k-1}·Δt + σ·√Δt·ε_k        （ε_k ~ N(0,1)）
 *              μ_k = μ_{k-1} + σ_μ·√Δt·ε_μ,k                （随机游走，允许退化速率时变）
 *   观测方程： z_k = x_k + ν_k                              （ν_k ~ N(0, σ_obs²)）
 * </pre>
 * 在 dt = 1 的日尺度下，上式等价于线性 Wiener 退化过程 X(t) = x₀ + μt + σB(t)
 * （Si et al. 2011, MSSP 35(1-2):219-237），因此当 σ_μ → 0 时粒子滤波的 RUL 均值应收敛到解析解
 * {@code E[RUL] = (w - x_k)/μ}，这正是单元测试 {@code ParticleFilterModelTest} 的校验口径。
 *
 * <h2>2. SIR 采样-权重-重采样</h2>
 * <ol>
 *   <li><b>预测</b>：由上一时刻粒子 {@code s_{k-1}^(i)} 依状态方程采样得到 {@code s_k^(i)}（先验）；</li>
 *   <li><b>权重</b>：{@code w_k^(i) ∝ w_{k-1}^(i) · p(z_k | s_k^(i))}
 *       = exp( -(z_k - x_k^(i))² / (2σ_obs²) )；归一化使 Σw = 1；</li>
 *   <li><b>重采样</b>：<b>系统重采样</b>（systematic resampling，Kitagawa 1996），
 *       以累积权重等间隔抽 N 个粒子，O(N) 复杂度且方差小于多项式重采样；</li>
 *   <li>有效粒子数 {@code N_eff = 1/Σ(w^i)²}，低于 {@code resampleThreshold·N} 时才重采样，抑制粒子退化。</li>
 * </ol>
 * 论文出处：Gordon N.J., Salmond D.J., Smith A.F.M. (1993). Novel approach to nonlinear/non-Gaussian
 * Bayesian state estimation. IEE Proceedings F, 140(2), 107-113.（bootstrap/SIR 粒子滤波）
 * Kitagawa G. (1996). Monte Carlo smoother for non-Gaussian state space models.
 * Journal of Computational and Graphical Statistics, 5(1), 1-25.（系统重采样）
 *
 * <h2>3. RUL 分布外推</h2>
 * 以滤波后粒子为初值，按状态方程向前推演直至 {@code x ≥ w}，记录每颗粒子的首达步数，
 * 其经验分布即 RUL 的后验分布；点估计取{p中位数}，置信区间取分位数
 * （分位数口径与 {@link RulMath#quantile} 一致）。
 *
 * @author PHM
 */
@Slf4j
@Component
public class ParticleFilterModel implements RulModel {

    /** 模型标识（契约 degradationModel 取值 PF） */
    public static final String CODE_PF = "PF";

    /** 默认粒子数 */
    public static final int DEFAULT_PARTICLE_COUNT = 500;
    /** 默认过程噪声（退化量）σ */
    public static final double DEFAULT_PROCESS_SIGMA = 0.01D;
    /** 默认退化速率随机游走噪声 σ_μ */
    public static final double DEFAULT_DRIFT_SIGMA = 0.0005D;
    /** 默认观测噪声 σ_obs */
    public static final double DEFAULT_OBSERVATION_SIGMA = 0.01D;
    /** 默认重采样阈值（N_eff / N） */
    public static final double DEFAULT_RESAMPLE_THRESHOLD = 0.5D;
    /** 粒子外推的最大步数（防止死循环） */
    private static final int MAX_PREDICT_STEPS = 20000;

    private final int particleCount;

    /**
     * 默认构造：500 颗粒子。
     */
    public ParticleFilterModel() {
        this(DEFAULT_PARTICLE_COUNT);
    }

    /**
     * 构造。
     *
     * @param particleCount 粒子数（&lt; 10 时回落为默认 500）
     */
    public ParticleFilterModel(int particleCount) {
        this.particleCount = particleCount < 10 ? DEFAULT_PARTICLE_COUNT : particleCount;
    }

    @Override
    public String getModelCode() {
        return CODE_PF;
    }

    @Override
    public String getModelName() {
        return "粒子滤波";
    }

    @Override
    public Fit fit(AlgoSeries series) {
        if (series == null || series.getValue() == null || series.getValue().length < 2) {
            throw new IllegalArgumentException("粒子滤波拟合至少需要 2 个观测点");
        }
        int n = series.size();
        double[] t = new double[n];
        double[] x = new double[n];
        System.arraycopy(series.getTime(), 0, t, 0, n);
        System.arraycopy(series.getValue(), 0, x, 0, n);

        // 用有限差分的均值/标准差给出 μ 与 σ 的初值（与最大似然同量纲）
        double[] dx = new double[n - 1];
        double[] dt = new double[n - 1];
        for (int i = 1; i < n; i++) {
            dt[i - 1] = t[i] - t[i - 1];
            dx[i - 1] = (x[i] - x[i - 1]) / Math.max(dt[i - 1], 1.0e-9D);
        }
        double mu0 = RulMath.mean(dx);
        double sigma0 = RulMath.std(dx) * Math.sqrt(Math.max(RulMath.mean(dt), 1.0e-6D));
        if (!Double.isFinite(sigma0) || sigma0 <= 0.0D) {
            sigma0 = DEFAULT_PROCESS_SIGMA;
        }
        Fit fit = new Fit();
        fit.setModelCode(getModelCode());
        fit.setMu(mu0);
        fit.setSigma(sigma0);
        fit.setBeta(1.0D);
        fit.setX0(x[n - 1]);
        fit.setSampleCount(n - 1);
        double rss = 0.0D;
        for (int i = 1; i < n; i++) {
            double pred = x[i - 1] + mu0 * (t[i] - t[i - 1]);
            rss += (x[i] - pred) * (x[i] - pred);
        }
        fit.setResidualSumOfSquares(rss);
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("mu", round(mu0, 8));
        params.put("sigma", round(sigma0, 8));
        params.put("particleCount", particleCount);
        params.put("x0", round(x[n - 1], 6));
        fit.setParams(params);
        return fit;
    }

    @Override
    public Predict predict(PredictRequest request) {
        if (request == null || request.getSeries() == null) {
            throw new IllegalArgumentException("粒子滤波预测需要退化序列");
        }
        int n = request.getSeries().size();
        double[] t = new double[n];
        double[] x = new double[n];
        System.arraycopy(request.getSeries().getTime(), 0, t, 0, n);
        System.arraycopy(request.getSeries().getValue(), 0, x, 0, n);

        Map<String, Object> p = request.getParams() == null ? new LinkedHashMap<>() : request.getParams();
        int nParticle = intParam(p, "particleCount", particleCount);
        double sigma = doubleParam(p, "sigma", DEFAULT_PROCESS_SIGMA);
        double sigmaMu = doubleParam(p, "sigmaMu", DEFAULT_DRIFT_SIGMA);
        double sigmaObs = doubleParam(p, "sigmaObs", DEFAULT_OBSERVATION_SIGMA);
        long seed = (long) doubleParam(p, "seed", 20261014.0D);
        double confidence = request.getConfidence() > 0.0D && request.getConfidence() < 1.0D
                ? request.getConfidence() : 0.9D;

        // 1) 粒子初始化：x ~ N(x_0, σ_obs²)，μ ~ N(μ̂, σ_μ_init²)
        double muHat = RulMath.safeDiv(x[n - 1] - x[0], t[n - 1] - t[0], 0.0D);
        double residStd = 0.0D;
        for (int i = 1; i < n; i++) {
            double pred = x[0] + muHat * (t[i] - t[0]);
            residStd += (x[i] - pred) * (x[i] - pred);
        }
        residStd = n > 1 ? Math.sqrt(residStd / (n - 1.0D)) : sigmaObs;
        double muStd = Math.max(Math.abs(muHat) * 0.5D, 1.0e-6D);

        Random rnd = new Random(seed);
        double[] px = new double[nParticle];
        double[] pmu = new double[nParticle];
        double[] pw = new double[nParticle];
        for (int i = 0; i < nParticle; i++) {
            px[i] = x[0] + (residStd > 0.0D ? rnd.nextGaussian() * residStd : 0.0D);
            pmu[i] = muHat + rnd.nextGaussian() * muStd;
            pw[i] = 1.0D / nParticle;
        }
        // 2) 序贯重要性采样 + 重采样
        int resampledTimes = 0;
        for (int k = 1; k < n; k++) {
            double dt = t[k] - t[k - 1];
            if (dt <= 0.0D) {
                dt = 1.0D;
            }
            double sqrtDt = Math.sqrt(dt);
            for (int i = 0; i < nParticle; i++) {
                px[i] = px[i] + pmu[i] * dt + sigma * sqrtDt * rnd.nextGaussian();
                pmu[i] = pmu[i] + sigmaMu * sqrtDt * rnd.nextGaussian();
            }
            double sumW = 0.0D;
            for (int i = 0; i < nParticle; i++) {
                double d = x[k] - px[i];
                pw[i] = Math.exp(-d * d / (2.0D * sigmaObs * sigmaObs));
                sumW += pw[i];
            }
            if (sumW <= 0.0D || !Double.isFinite(sumW)) {
                java.util.Arrays.fill(pw, 1.0D / nParticle);
            } else {
                for (int i = 0; i < nParticle; i++) {
                    pw[i] /= sumW;
                }
            }
            double sumW2 = 0.0D;
            for (int i = 0; i < nParticle; i++) {
                sumW2 += pw[i] * pw[i];
            }
            double nEff = sumW2 > 0.0D ? 1.0D / sumW2 : nParticle;
            if (nEff < DEFAULT_RESAMPLE_THRESHOLD * nParticle) {
                systematicResample(px, pmu, pw, rnd);
                resampledTimes++;
            }
        }
        double muFiltered = 0.0D;
        for (int i = 0; i < nParticle; i++) {
            muFiltered += pw[i] * pmu[i];
        }

        // 3) 外推 RUL 分布
        double w = request.getThreshold();
        double[] rulSamples = new double[nParticle];
        boolean allCross = true;
        for (int i = 0; i < nParticle; i++) {
            double xi = px[i];
            double mui = pmu[i];
            int steps = 0;
            if (xi >= w) {
                rulSamples[i] = 0.0D;
                continue;
            }
            while (xi < w && steps < MAX_PREDICT_STEPS) {
                xi += mui + sigma * rnd.nextGaussian();
                steps++;
            }
            if (xi < w) {
                allCross = false;
                rulSamples[i] = MAX_PREDICT_STEPS;
            } else {
                rulSamples[i] = steps;
            }
        }
        java.util.Arrays.sort(rulSamples);

        Predict predict = new Predict();
        predict.setRulUnit(request.getSeries().getUnit() == null ? "DAY" : request.getSeries().getUnit());
        predict.setConfidence(confidence);
        predict.setCurrentValue(x[n - 1]);
        predict.setThreshold(w);
        predict.setHistoryTime(t);
        predict.setHistoryValue(x);
        predict.setRulValue(round(RulMath.quantile(rulSamples, 0.5D), 4));
        predict.setRulLower(round(RulMath.quantile(rulSamples, 0.5D - confidence / 2.0D), 4));
        predict.setRulUpper(round(RulMath.quantile(rulSamples, 0.5D + confidence / 2.0D), 4));
        Map<String, Double> percentiles = new LinkedHashMap<>();
        percentiles.put("p05", round(RulMath.quantile(rulSamples, 0.05D), 4));
        percentiles.put("p25", round(RulMath.quantile(rulSamples, 0.25D), 4));
        percentiles.put("p50", predict.getRulValue());
        percentiles.put("p75", round(RulMath.quantile(rulSamples, 0.75D), 4));
        percentiles.put("p95", round(RulMath.quantile(rulSamples, 0.95D), 4));
        predict.setPercentiles(percentiles);

        Map<String, Object> params = new LinkedHashMap<>();
        params.put("particleCount", nParticle);
        params.put("muFiltered", round(muFiltered, 8));
        params.put("sigmaProcess", round(sigma, 8));
        params.put("sigmaDrift", round(sigmaMu, 8));
        params.put("sigmaObs", round(sigmaObs, 8));
        params.put("resampledTimes", resampledTimes);
        params.put("x0", round(x[n - 1], 6));
        params.put("threshold", round(w, 6));
        predict.setParams(params);
        predict.setMetrics(buildMetrics(t, x, muFiltered, w));
        predict.setRemark(allCross
                ? String.format("粒子滤波（N=%d，重采样 %d 次）在线更新退化速率 μ=%.6g，"
                + "以中位数作为点估计", nParticle, resampledTimes, muFiltered)
                : String.format("粒子滤波（N=%d）部分粒子在 %d 步内未触及阈值，分位数右端可能被截断",
                nParticle, MAX_PREDICT_STEPS));

        buildCurve(predict, px, pmu, w, sigma, confidence, rnd, Math.min(horizonSteps(request.getHorizonDays()), 365));
        return predict;
    }

    /**
     * 系统重采样（Kitagawa 1996）：以累积权重等间隔抽取 N 个粒子。
     *
     * @param px    退化量粒子（原地修改）
     * @param pmu   速率粒子（原地修改）
     * @param pw    归一化权重（读取后重置为 1/N）
     * @param rnd   随机数发生器
     */
    private void systematicResample(double[] px, double[] pmu, double[] pw, Random rnd) {
        int n = px.length;
        double[] cw = new double[n];
        double acc = 0.0D;
        for (int i = 0; i < n; i++) {
            acc += pw[i];
            cw[i] = acc;
        }
        double u0 = rnd.nextDouble() / n;
        int j = 0;
        double[] nx = new double[n];
        double[] nmu = new double[n];
        for (int i = 0; i < n; i++) {
            double target = u0 + (double) i / n;
            while (j < n - 1 && cw[j] < target) {
                j++;
            }
            nx[i] = px[j];
            nmu[i] = pmu[j];
        }
        System.arraycopy(nx, 0, px, 0, n);
        System.arraycopy(nmu, 0, pmu, 0, n);
        java.util.Arrays.fill(pw, 1.0D / n);
    }

    /**
     * 由粒子外推生成曲线：每个未来步长统计粒子分位数得到上下界。
     *
     * @param predict    预测结果（原地写曲线字段）
     * @param px         滤波后粒子退化量
     * @param pmu        滤波后粒子退化速率
     * @param w          失效阈值
     * @param sigma      过程噪声
     * @param confidence 置信水平
     * @param rnd        随机数发生器
     * @param steps      外推步数
     */
    private void buildCurve(Predict predict, double[] px, double[] pmu, double w, double sigma,
                            double confidence, Random rnd, int steps) {
        int n = px.length;
        double[] cx = px.clone();
        double[] cm = pmu.clone();
        double lowerQ = 0.5D - confidence / 2.0D;
        double upperQ = 0.5D + confidence / 2.0D;
        double[] pt = new double[steps + 1];
        double[] mean = new double[steps + 1];
        double[] lower = new double[steps + 1];
        double[] upper = new double[steps + 1];
        double tk = predict.getHistoryTime()[predict.getHistoryTime().length - 1];
        for (int s = 0; s <= steps; s++) {
            double[] copy = cx.clone();
            pt[s] = tk + s;
            mean[s] = RulMath.mean(copy);
            lower[s] = RulMath.quantile(copy, lowerQ);
            upper[s] = RulMath.quantile(copy, upperQ);
            for (int i = 0; i < n; i++) {
                cx[i] += cm[i] + sigma * rnd.nextGaussian();
            }
        }
        predict.setPredictTime(pt);
        predict.setPredictMean(mean);
        predict.setPredictLower(lower);
        predict.setPredictUpper(upper);
        predict.setHorizonSteps(steps);
    }

    /**
     * 无回测数据时使用<b>历史一步预测残差</b>作为误差口径给出 rmse/mae/score：
     * 以恒定速率模型 {@code x̂_i = x_{i-1} + μ̂·Δt} 在历史窗口上滚动一步预测。
     * 该口径与留一法回测同源（都是"用历史数据自校"），但计算量为 O(n)；
     * {@code picp}（区间覆盖概率）需要真实失效时刻才能评估，此处置 null 并在注释中说明。
     *
     * @param t   时间轴
     * @param x   退化量
     * @param mu  速率
     * @param w   阈值
     * @return 指标 Map
     */
    private Map<String, Object> buildMetrics(double[] t, double[] x, double mu, double w) {
        Map<String, Object> metrics = new LinkedHashMap<>();
        int n = x.length;
        if (n < 3) {
            metrics.put("rmse", null);
            metrics.put("mae", null);
            metrics.put("score", null);
            metrics.put("picp", null);
            return metrics;
        }
        double[] err = new double[n - 1];
        double sse = 0.0D;
        double sae = 0.0D;
        for (int i = 1; i < n; i++) {
            double pred = x[i - 1] + mu * (t[i] - t[i - 1]);
            err[i - 1] = x[i] - pred;
            sse += err[i - 1] * err[i - 1];
            sae += Math.abs(err[i - 1]);
        }
        double rmse = Math.sqrt(sse / err.length);
        double mae = sae / err.length;
        double sd = RulMath.std(err);
        metrics.put("rmse", round(rmse, 4));
        metrics.put("mae", round(mae, 4));
        // score：PHM08 挑战赛评分思想（非对称评分）的归一化变体，越小越好
        metrics.put("score", round(sd > 0.0D ? rmse * rmse / (sd * sd) : rmse * rmse, 4));
        metrics.put("picp", null);
        metrics.put("metricNote", "rmse/mae/score 由历史一步预测残差得到；picp 需真实失效时刻，暂缺");
        metrics.put("failureThreshold", round(w, 6));
        return metrics;
    }

    /** 步数换算 */
    private static int horizonSteps(Integer horizonDays) {
        int h = horizonDays == null || horizonDays <= 0 ? 365 : horizonDays;
        return Math.min(Math.max(h, 10), 1095);
    }

    private static int intParam(Map<String, Object> p, String key, int defaultValue) {
        Object v = p == null ? null : p.get(key);
        if (v instanceof Number) {
            return ((Number) v).intValue();
        }
        return defaultValue;
    }

    private static double doubleParam(Map<String, Object> p, String key, double defaultValue) {
        Object v = p == null ? null : p.get(key);
        if (v instanceof Number) {
            return ((Number) v).doubleValue();
        }
        if (v instanceof String) {
            try {
                return Double.parseDouble((String) v);
            } catch (NumberFormatException ignored) {
                return defaultValue;
            }
        }
        return defaultValue;
    }

    private static double round(double v, int scale) {
        if (!Double.isFinite(v)) {
            return v;
        }
        double f = Math.pow(10.0D, scale);
        return Math.round(v * f) / f;
    }

}
