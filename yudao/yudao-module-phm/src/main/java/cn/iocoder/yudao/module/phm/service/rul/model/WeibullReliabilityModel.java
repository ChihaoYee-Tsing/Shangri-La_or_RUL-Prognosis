package cn.iocoder.yudao.module.phm.service.rul.model;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;

/**
 * 两参数 Weibull 可靠性模型（Java 内置版，真算），用于低频/事件型设备的寿命与可靠性评估。
 *
 * <h2>1. 可靠度函数</h2>
 * <pre>
 *   R(t) = exp( -(t/η)^β )
 *   F(t) = 1 - R(t)
 *   f(t) = (β/η)·(t/η)^(β-1)·exp( -(t/η)^β )
 *   λ(t) = (β/η)·(t/η)^(β-1)          （失效率函数，β&lt;1 早期失效 / β=1 随机失效 / β&gt;1 耗损失效，即"浴盆曲线"中段与末段）
 * </pre>
 * 其中 β 为形状参数（shape），η 为尺度参数（scale，特征寿命）。
 *
 * <h2>2. 极大似然估计</h2>
 * 完全样本的对数似然：
 * <pre>
 *   ℓ(β,η) = n·ln β - n·β·ln η + (β-1)·Σ ln x_i - Σ (x_i/η)^β
 * </pre>
 * 对 η 求偏导置零：
 * <pre>
 *   η̂ = ( (1/n)·Σ x_i^β )^(1/β)
 * </pre>
 * 代回后对 β 求偏导置零，得到仅含 β 的<b>非线性方程</b>（Lawless 1982, §4.2）：
 * <pre>
 *   Σ x_i^β·ln x_i / Σ x_i^β  -  1/β  =  (1/n)·Σ ln x_i
 * </pre>
 * 采用「网格扫描定位符号变化 + 二分法求根」求解（{@link #solveBeta}），
 * 网格用于避免 Newton 迭代在平坦区间发散（Weibull β 的似然曲面在 β→∞ 附近极为平坦）。
 *
 * <h2>3. 右删失（suspended）修正</h2>
 * 对到寿未失效（右删失）样本，似然项为 R(x) 而非 f(x)，即 δ_i = 1 表示失效、δ_i = 0 表示删失时
 * <pre>
 *   ℓ(β,η) = Σ [ δ_i·(ln β - β·ln η + (β-1)·ln x_i) - (x_i/η)^β ]
 * </pre>
 * 因此 η̂ 与 β 方程修正为：
 * <pre>
 *   η̂ = ( Σ x_i^β / Σ δ_i )^(1/β)
 *    Σ δ_i·x_i^β·ln x_i / Σ δ_i·x_i^β  -  1/β  =  ( Σ δ_i·ln x_i ) / Σ δ_i
 * </pre>
 * 即删失样本只通过 (x_i/η)^β 项影响似然（不进入 β 的分子/分母），这正是"likelihood 校正"。
 *
 * <h2>4. 可靠性指标</h2>
 * <pre>
 *   MTBF = η·Γ(1 + 1/β)                       （Γ 由 Lanczos 近似实现，见 {@link RulMath#gamma}）
 *   B100p = η·( -ln(1-p) )^(1/β)              （p 失效分位寿命；B10 取 p=0.10，B50 取 p=0.50）
 *   RUL(t_c) = E[T - t_c | T &gt; t_c]           （已服役 t_c 后的条件平均剩余寿命，数值积分）
 * </pre>
 *
 * <p><b>论文出处</b>：Weibull W. (1951). A statistical distribution function of wide applicability.
 * Journal of Applied Mechanics, 18(3), 293-297.（威布尔分布原始文献）
 * Lawless J.F. (1982/2003). <i>Statistical Models and Methods for Lifetime Data</i>. Wiley, §4.2
 * （两参数威布尔 MLE 与右删失似然）
 * Nelson W. (1990). <i>Accelerated Testing: Statistical Models, Test Plans, and Data Analyses</i>. Wiley.
 * （B10 寿命与可靠性寿命试验数据剖析）</p>
 *
 * @author PHM
 */
@Slf4j
@Component
public class WeibullReliabilityModel implements RulModel {

    /** 模型标识（契约 degradationModel 取值 WEIBULL） */
    public static final String CODE_WEIBULL = "WEIBULL";

    /** β 网格搜索下界 */
    private static final double BETA_LO = 0.05D;
    /** β 网格搜索上界 */
    private static final double BETA_HI = 20.0D;
    /** β 网格粒度 */
    private static final int BETA_GRID = 400;
    /** 条件 RUL 数值积分步数 */
    private static final int RUL_INTEGRATION_STEPS = 2000;
    /** 随机种子（可复现） */
    private static final long SEED = 20261014L;

    @Override
    public String getModelCode() {
        return CODE_WEIBULL;
    }

    @Override
    public String getModelName() {
        return "Weibull可靠性模型";
    }

    // ==================================================================================
    // 拟合
    // ==================================================================================

    @Override
    public Fit fit(AlgoSeries series) {
        if (series == null || series.getValue() == null || series.getValue().length == 0) {
            throw new IllegalArgumentException("Weibull 拟合需要至少 1 个寿命/间隔观测");
        }
        // 退化轨迹拟合：把相邻增量时间间隔当作"寿命间隔"样本（适用于按时间段统计失效的场景）
        int n = series.size();
        List<Double> intervals = new ArrayList<>();
        if (n >= 2) {
            for (int i = 1; i < n; i++) {
                double d = series.getTime()[i] - series.getTime()[i - 1];
                if (d > 0.0D) {
                    intervals.add(d);
                }
            }
        }
        if (intervals.isEmpty()) {
            intervals.add(series.getTime()[0] > 0.0D ? series.getTime()[0] : 1.0D);
        }
        double[] arr = intervals.stream().mapToDouble(Double::doubleValue).toArray();
        Fit fit = fit(arr, new double[0]);
        return fit;
    }

    /**
     * 两参数威布尔 MLE（支持右删失）。
     *
     * @param intervals 失效时间（间隔）数组，单位同数据集（DAY/HOUR/CYCLE）
     * @param suspended 右删失时间数组（到寿未失效），可为空数组或 null
     * @return 拟合结果
     */
    public Fit fit(double[] intervals, double[] suspended) {
        double[] x = sanitize(intervals);
        double[] s = sanitize(suspended);
        int nf = x.length;
        int ns = s.length;
        int n = nf + ns;
        if (n == 0) {
            throw new IllegalArgumentException("Weibull 拟合需要至少 1 个有效观测值（失效或删失）");
        }
        double[] all = new double[n];
        double[] delta = new double[n];
        for (int i = 0; i < nf; i++) {
            all[i] = x[i];
            delta[i] = 1.0D;
        }
        for (int i = 0; i < ns; i++) {
            all[nf + i] = s[i];
            delta[nf + i] = 0.0D;
        }

        double beta = solveBeta(all, delta);
        double eta = solveEta(all, delta, beta);
        if (!Double.isFinite(eta) || eta <= 0.0D) {
            eta = Math.max(RulMath.mean(all), 1.0D);
        }
        double mtbf = eta * RulMath.gamma(1.0D + 1.0D / beta);

        Fit fit = new Fit();
        fit.setModelCode(getModelCode());
        fit.setBeta(beta);
        fit.setEta(eta);
        fit.setMtbf(mtbf);
        fit.setB10(bLife(beta, eta, 0.10D));
        fit.setB50(bLife(beta, eta, 0.50D));
        fit.setFailureCount(nf);
        fit.setSuspendedCount(ns);
        fit.setMeanLife(RulMath.mean(all));
        fit.setLogLikelihood(logLikelihood(all, delta, beta, eta));
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("beta", round(beta, 6));
        params.put("eta", round(eta, 6));
        params.put("mtbf", round(mtbf, 6));
        params.put("b10", round(fit.getB10(), 6));
        params.put("b50", round(fit.getB50(), 6));
        params.put("failureCount", nf);
        params.put("suspendedCount", ns);
        params.put("sampleCount", n);
        fit.setParams(params);
        return fit;
    }

    /**
     * 求解 β 的 MLE 方程（支持右删失）。
     *
     * <pre>
     *   g(β) = Σ δ_i·x_i^β·ln x_i / Σ δ_i·x_i^β - 1/β - Σ δ_i·ln x_i / Σ δ_i = 0
     * </pre>
     * 先用 {@value #BETA_GRID} 点网格（对数均匀）定位 g(β) 变号区间，再二分求根；
     * 若无变号点则取使 |g(β)| 最小的网格点。
     *
     * @param all   全部观测（失效 + 删失）
     * @param delta 1 表示失效，0 表示右删失
     * @return β̂
     */
    public double solveBeta(double[] all, double[] delta) {
        double prevBeta = Double.NaN;
        double prevG = Double.NaN;
        double bestBeta = 1.0D;
        double bestAbs = Double.MAX_VALUE;
        for (int i = 0; i <= BETA_GRID; i++) {
            // 对数均匀网格，使小 β 区间也有足够分辨率
            double ratio = (double) i / BETA_GRID;
            double beta = BETA_LO * Math.pow(BETA_HI / BETA_LO, ratio);
            double g = betaEquation(all, delta, beta);
            if (Math.abs(g) < bestAbs) {
                bestAbs = Math.abs(g);
                bestBeta = beta;
            }
            if (!Double.isNaN(prevG) && prevG * g < 0.0D) {
                // g(β) 单调递增（Weibull 似然方程的已知性质），有变号点即可二分求根
                return RulMath.bisect(b -> betaEquation(all, delta, b), prevBeta, beta, 1.0e-8D);
            }
            prevBeta = beta;
            prevG = g;
        }
        return bestBeta;
    }

    /**
     * β 的 MLE 方程残差 g(β)（见 {@link #solveBeta}）。
     *
     * @param all  观测
     * @param delta 失效指示
     * @param beta 形状参数
     * @return g(β)
     */
    public double betaEquation(double[] all, double[] delta, double beta) {
        double num = 0.0D;
        double den = 0.0D;
        double sumDeltaLogX = 0.0D;
        double sumDelta = 0.0D;
        for (int i = 0; i < all.length; i++) {
            double xb = Math.pow(all[i], beta);
            double d = delta[i];
            num += d * xb * Math.log(all[i]);
            den += d * xb;
            sumDeltaLogX += d * Math.log(all[i]);
            sumDelta += d;
        }
        if (den <= 0.0D || sumDelta <= 0.0D) {
            // 全部为删失样本：无法辨识 β，回退为 η̂ 已知时的经典解（此处返回 1.0 使 g=0）
            return 0.0D;
        }
        return num / den - 1.0D / beta - sumDeltaLogX / sumDelta;
    }

    /**
     * 由 β 求 η 的 MLE。
     *
     * <pre>
     *   η̂ = ( Σ x_i^β / Σ δ_i )^(1/β)
     * </pre>
     * 完全样本时 Σδ_i = n，退化为经典形式 η̂ = ((1/n)Σx_i^β)^(1/β)。
     *
     * @param all  观测
     * @param delta 失效指示
     * @param beta β
     * @return η̂
     */
    public double solveEta(double[] all, double[] delta, double beta) {
        double sumXb = 0.0D;
        double sumDelta = 0.0D;
        for (int i = 0; i < all.length; i++) {
            sumXb += Math.pow(all[i], beta);
            sumDelta += delta[i];
        }
        if (sumDelta <= 0.0D) {
            sumDelta = all.length;
        }
        return Math.pow(sumXb / sumDelta, 1.0D / beta);
    }

    /**
     * 对数似然（右删失形式，见类注释式(3)）。
     *
     * @param all   观测
     * @param delta 失效指示
     * @param beta  β
     * @param eta   η
     * @return ℓ(β,η)
     */
    public double logLikelihood(double[] all, double[] delta, double beta, double eta) {
        double ll = 0.0D;
        for (int i = 0; i < all.length; i++) {
            double x = all[i];
            double d = delta[i];
            if (d > 0.0D) {
                ll += Math.log(beta) - beta * Math.log(eta) + (beta - 1.0D) * Math.log(x);
            }
            ll -= Math.pow(x / eta, beta);
        }
        return ll;
    }

    /**
     * B100p 寿命：{@code B100p = η·(-ln(1-p))^(1/β)}。
     *
     * @param beta β
     * @param eta  η
     * @param p    失效概率，如 0.10 对应 B10
     * @return 寿命分位
     */
    public double bLife(double beta, double eta, double p) {
        return eta * Math.pow(-Math.log(1.0D - p), 1.0D / beta);
    }

    // ==================================================================================
    // 可靠度 / RUL
    // ==================================================================================

    /**
     * 可靠度 R(t) = exp(-(t/η)^β)。
     *
     * @param t    时间
     * @param beta β
     * @param eta  η
     * @return 可靠度
     */
    public double reliability(double t, double beta, double eta) {
        if (t <= 0.0D) {
            return 1.0D;
        }
        return Math.exp(-Math.pow(t / eta, beta));
    }

    /**
     * 条件平均剩余寿命（Mean Residual Life）：{@code E[T - t_c | T &gt; t_c]}。
     *
     * <p>由 {@code E[T - t_c | T &gt; t_c] = ∫_{t_c}^{∞} R(t)dt / R(t_c)} 梯形数值积分求得
     * （d 步长细分，积分上限取 R(t) &lt; 1e-10 处截断）。
     *
     * @param tCurrent 当前已服役时间
     * @param beta     β
     * @param eta      η
     * @return 条件平均剩余寿命
     */
    public double meanResidualLife(double tCurrent, double beta, double eta) {
        double rNow = reliability(tCurrent, beta, eta);
        if (rNow <= 1.0e-12D) {
            return 0.0D;
        }
        double hi = Math.max(tCurrent + eta * 10.0D, 1.0D);
        // 找到 R 足够小的积分上限
        for (int i = 0; i < 60 && reliability(hi, beta, eta) > 1.0e-10D; i++) {
            hi *= 1.5D;
        }
        double h = (hi - tCurrent) / RUL_INTEGRATION_STEPS;
        double area = 0.0D;
        double prev = rNow;
        for (int i = 1; i <= RUL_INTEGRATION_STEPS; i++) {
            double cur = reliability(tCurrent + i * h, beta, eta);
            area += 0.5D * (prev + cur) * h;
            prev = cur;
        }
        return area / rNow;
    }

    /**
     * 条件寿命分位数：求 t 使 {@code P(T ≤ t | T &gt; t_c) = p}。
     *
     * <p>条件 CDF 为 {@code 1 - R(t)/R(t_c)}，令其等于 p 得
     * {@code t = η·(-ln( R(t_c)·(1-p) ))^(1/β)}（闭式解）。
     *
     * @param tCurrent 当前已服役时间
     * @param beta     β
     * @param eta      η
     * @param p        条件失效概率 ∈ (0,1)
     * @return 绝对寿命分位（总寿命），剩余寿命 = 返回值 - tCurrent
     */
    public double conditionalLifeQuantile(double tCurrent, double beta, double eta, double p) {
        double rNow = reliability(tCurrent, beta, eta);
        double target = rNow * (1.0D - p);
        if (target <= 0.0D) {
            return Double.POSITIVE_INFINITY;
        }
        return eta * Math.pow(-Math.log(target), 1.0D / beta);
    }

    @Override
    public Predict predict(PredictRequest request) {
        if (request == null) {
            throw new IllegalArgumentException("Weibull 预测需要请求参数");
        }
        // 参数来源优先级：params 中显式给出的 beta/eta > 由序列拟合
        Map<String, Object> p = request.getParams() == null ? new LinkedHashMap<>() : request.getParams();
        double beta = doubleParam(p, "beta", Double.NaN);
        double eta = doubleParam(p, "eta", Double.NaN);
        if (!Double.isFinite(beta) || !Double.isFinite(eta) || beta <= 0.0D || eta <= 0.0D) {
            double[] intervals = doubleArrayParam(p, "intervals");
            double[] suspended = doubleArrayParam(p, "suspended");
            if (intervals.length > 0) {
                Fit fit = fit(intervals, suspended);
                beta = fit.getBeta();
                eta = fit.getEta();
            } else if (request.getSeries() != null && request.getSeries().size() >= 2) {
                Fit fit = fit(request.getSeries());
                beta = fit.getBeta();
                eta = fit.getEta();
            } else {
                throw new IllegalArgumentException("Weibull 预测需要 beta/eta 参数、intervals 或至少 2 点历史序列");
            }
        }
        double confidence = request.getConfidence() > 0.0D && request.getConfidence() < 1.0D
                ? request.getConfidence() : 0.9D;
        // 当前已服役时间：优先使用 params.currentAge，否则取序列时间轴最后一点
        double tCurrent = doubleParam(p, "currentAge", Double.NaN);
        double[] t = request.getSeries() == null ? new double[0] : request.getSeries().getTime();
        if (!Double.isFinite(tCurrent)) {
            tCurrent = t.length > 0 ? t[t.length - 1] : 0.0D;
        }

        double mr = meanResidualLife(tCurrent, beta, eta);
        Predict predict = new Predict();
        predict.setRulUnit(request.getSeries() != null && request.getSeries().getUnit() != null
                ? request.getSeries().getUnit() : "DAY");
        predict.setConfidence(confidence);
        predict.setThreshold(request.getThreshold());
        predict.setCurrentValue(tCurrent);
        predict.setRulValue(round(mr, 4));
        predict.setRulLower(round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.5D - confidence / 2.0D)
                - tCurrent, 0.0D), 4));
        predict.setRulUpper(round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.5D + confidence / 2.0D)
                - tCurrent, 0.0D), 4));
        Map<String, Double> percentiles = new LinkedHashMap<>();
        percentiles.put("p05", round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.05D) - tCurrent, 0.0D), 4));
        percentiles.put("p25", round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.25D) - tCurrent, 0.0D), 4));
        percentiles.put("p50", round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.50D) - tCurrent, 0.0D), 4));
        percentiles.put("p75", round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.75D) - tCurrent, 0.0D), 4));
        percentiles.put("p95", round(Math.max(conditionalLifeQuantile(tCurrent, beta, eta, 0.95D) - tCurrent, 0.0D), 4));
        predict.setPercentiles(percentiles);
        if (request.getSeries() != null) {
            predict.setHistoryTime(t);
            predict.setHistoryValue(request.getSeries().getValue());
        }
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("beta", round(beta, 6));
        params.put("eta", round(eta, 6));
        params.put("mtbf", round(eta * RulMath.gamma(1.0D + 1.0D / beta), 6));
        params.put("mtbfFormula", "MTBF = eta * Gamma(1 + 1/beta)");
        params.put("b10", round(bLife(beta, eta, 0.10D), 6));
        params.put("b50", round(bLife(beta, eta, 0.50D), 6));
        params.put("currentAge", round(tCurrent, 6));
        params.put("reliabilityAtCurrentAge", round(reliability(tCurrent, beta, eta), 6));
        params.put("failureRateAtCurrentAge",
                round(beta / eta * Math.pow(Math.max(tCurrent, 1.0e-9D) / eta, beta - 1.0D), 8));
        predict.setParams(params);
        predict.setRemark(String.format("Weibull 可靠性模型：形状 β=%.3f、尺度 η=%.3f、MTBF=%.3f，"
                        + "当前已服役 %.1f，可靠度 %.4f，条件平均剩余寿命 %.1f",
                beta, eta, eta * RulMath.gamma(1.0D + 1.0D / beta), tCurrent,
                reliability(tCurrent, beta, eta), mr));

        // 可靠度曲线（R(t) 与 f(t)），供前端画图
        int steps = Math.min(Math.max(request.getHorizonDays() == null ? 365 : request.getHorizonDays(), 10), 1095);
        double tEnd = Math.max(eta * 2.5D, tCurrent + steps);
        double[] ct = new double[steps + 1];
        double[] cr = new double[steps + 1];
        double[] cl = new double[steps + 1];
        double[] cu = new double[steps + 1];
        for (int i = 0; i <= steps; i++) {
            double tt = tEnd * i / steps;
            ct[i] = round(tt, 4);
            cr[i] = round(reliability(tt, beta, eta), 6);
            // 上下界用 B10 / B50 分位寿命构造的保守带（R=0.9 / R=0.5 参考线）
            cl[i] = round(bLife(beta, eta, 0.10D), 6);
            cu[i] = round(bLife(beta, eta, 0.50D), 6);
        }
        predict.setPredictTime(ct);
        predict.setPredictMean(cr);
        predict.setPredictLower(cl);
        predict.setPredictUpper(cu);

        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("rmse", null);
        metrics.put("mae", null);
        metrics.put("score", null);
        metrics.put("picp", null);
        metrics.put("metricNote", "Weibull 为可靠性统计模型，无逐点轨迹预测，故 rmse/mae/picp 置空；"
                + "可用 B10/MTBF 与实测失效间隔做拟合优度检验");
        metrics.put("logLikelihood", round(logLikelihoodFromParams(p, beta, eta), 4));
        predict.setMetrics(metrics);
        return predict;
    }

    /** 参数直接给出时无法回算似然，返回 NaN 占位 */
    private double logLikelihoodFromParams(Map<String, Object> p, double beta, double eta) {
        double[] intervals = doubleArrayParam(p, "intervals");
        double[] suspended = doubleArrayParam(p, "suspended");
        if (intervals.length == 0 && suspended.length == 0) {
            return Double.NaN;
        }
        double[] all = new double[intervals.length + suspended.length];
        double[] delta = new double[all.length];
        for (int i = 0; i < intervals.length; i++) {
            all[i] = intervals[i];
            delta[i] = 1.0D;
        }
        for (int i = 0; i < suspended.length; i++) {
            all[intervals.length + i] = suspended[i];
            delta[intervals.length + i] = 0.0D;
        }
        return logLikelihood(all, delta, beta, eta);
    }

    /**
     * 用逆变换法生成 Weibull 样本 {@code T = η·(-ln U)^(1/β)}，供仿真与自检使用。
     *
     * @param beta  β
     * @param eta   η
     * @param count 样本数
     * @param seed  随机种子
     * @return 样本数组
     */
    public double[] sample(double beta, double eta, int count, long seed) {
        Random rnd = new Random(seed);
        double[] out = new double[count];
        for (int i = 0; i < count; i++) {
            double u = rnd.nextDouble();
            out[i] = eta * Math.pow(-Math.log(Math.max(u, 1.0e-12D)), 1.0D / beta);
        }
        return out;
    }

    /** 过滤非正/非有限值 */
    private static double[] sanitize(double[] input) {
        if (input == null || input.length == 0) {
            return new double[0];
        }
        int cnt = 0;
        for (double v : input) {
            if (Double.isFinite(v) && v > 0.0D) {
                cnt++;
            }
        }
        double[] out = new double[cnt];
        int idx = 0;
        for (double v : input) {
            if (Double.isFinite(v) && v > 0.0D) {
                out[idx++] = v;
            }
        }
        return out;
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

    @SuppressWarnings("unchecked")
    private static double[] doubleArrayParam(Map<String, Object> p, String key) {
        Object v = p == null ? null : p.get(key);
        if (v instanceof double[]) {
            return (double[]) v;
        }
        if (v instanceof List) {
            List<Object> list = (List<Object>) v;
            double[] out = new double[list.size()];
            for (int i = 0; i < list.size(); i++) {
                Object o = list.get(i);
                out[i] = o instanceof Number ? ((Number) o).doubleValue() : Double.NaN;
            }
            return out;
        }
        return new double[0];
    }

    private static double round(double v, int scale) {
        if (!Double.isFinite(v)) {
            return v;
        }
        double f = Math.pow(10.0D, scale);
        return Math.round(v * f) / f;
    }

}
