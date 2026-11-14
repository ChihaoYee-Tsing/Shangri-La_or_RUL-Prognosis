package cn.iocoder.yudao.module.phm.service.rul.model;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Random;

/**
 * 线性 / 非线性 Wiener 退化过程剩余寿命预测模型（Java 内置版，真算不算假）。
 *
 * <h2>1. 退化过程定义</h2>
 * <pre>
 *   X(t) = x₀ + μ·Λ(t) + σ·B(Λ(t)),     Λ(t) = t^β
 * </pre>
 * 其中 B(·) 为标准布朗运动，μ 为漂移系数（退化速率），σ 为扩散系数（个体/测量随机性），
 * β 为非线性时间尺度参数：<b>β = 1 时退化为经典线性 Wiener 过程 X(t) = x₀ + μt + σB(t)</b>。
 * 由于 Λ(t) 单调递增（t&gt;0, β&gt;0），令 Y(τ) = X(Λ⁻¹(τ)) = x₀ + μτ + σB(τ) 是标准 Wiener 过程。
 *
 * <p><b>论文出处</b>：Si X.S., Wang W., Hu C.H., Zhou D.H. (2013).
 * <i>Remaining useful life estimation based on a nonlinear diffusion degradation process</i>.
 * IEEE Transactions on Reliability, 62(1), 179-189.（非线性 Wiener 退化过程与首达时间建模）
 * 另见 Si et al. (2011) MSSP 35(1-2):219-237（Wiener 过程 + 递归滤波的 RUL 估计）。</p>
 *
 * <h2>2. 参数极大似然估计（MLE）</h2>
 * 设观测 (t₀,x₀), (t₁,x₁), …, (t_n,x_n)，记 Δx_i = x_i - x_{i-1}，Λ_i = Λ(t_i)，
 * ΔΛ_i = Λ(t_i) - Λ(t_{i-1})，则增量服从
 * <pre>
 *   Δx_i = μ·ΔΛ_i + σ·√(ΔΛ_i)·ε_i,    ε_i ~ N(0, 1) 独立
 *   ⇒ Δx_i ~ N( μ·ΔΛ_i , σ²·ΔΛ_i )
 * </pre>
 * 对数似然（丢弃与参数无关的常数项）：
 * <pre>
 *   ℓ(μ,σ²) = -n/2·ln(2π) - 1/2·Σ ln(ΔΛ_i) - n/2·ln σ² - (1/(2σ²))·Σ (Δx_i - μΔΛ_i)²/ΔΛ_i
 * </pre>
 * 记 <b>a_i = ΔΛ_i</b>（题设记号），并令
 * <pre>
 *   b̂ = Σ Δx_i·a_i = Σ Δx_i·ΔΛ_i
 *   ĉ = Σ a_i      = Σ ΔΛ_i
 *   â = Σ Δx_i     （线性 β=1 且等间隔时 â/ĉ 即最小二乘斜率）
 * </pre>
 * 对 μ 求偏导置零得
 * <pre>
 *   μ̂ = Σ Δx_i / Σ ΔΛ_i
 * </pre>
 * 对 σ² 求偏导置零得
 * <pre>
 *   σ̂² = (1/n)·Σ (Δx_i - μ̂·ΔΛ_i)² / ΔΛ_i
 * </pre>
 * β 无法解析求出，故用<b>一维网格搜索 + 黄金分割搜索</b>最小化负对数似然
 * （β ∈ [0.2, 3]，见 {@link #betaGridSearch}；黄金分割法见 Kiefer 1953）。
 *
 * <h2>3. 首达时间（FHT）与剩余寿命分布</h2>
 * 失效定义为退化量首次达到阈值 w（w &gt; x(t_k)），首达时间
 * <pre>
 *   T = inf{ t &gt; t_k : X(t) ≥ w }
 * </pre>
 * 对标准 Wiener 过程，T - t_k（在 Λ 时间尺度上）服从<b>逆高斯分布</b>
 * IG(mean = (w-x₀)/μ, shape = (w-x₀)²/σ²)，密度函数（Si et al. 2013 式(9)；Chhikara &amp; Folks 1989）：
 * <pre>
 *   f(t) = (w - x₀) / √(2πσ²t³) · exp( -(w - x₀ - μt)² / (2σ²t) )
 * </pre>
 * 均值与方差（逆高斯分布性质）：
 * <pre>
 *   E[T]   = (w - x₀)/μ
 *   Var[T] = (w - x₀)·σ²/μ³
 * </pre>
 * 置信区间由逆高斯分位数给出：{@link RulMath#invGaussQuantile} 对 CDF 做二分数值求根
 * （CDF 用正态分布 Φ 表示，Φ⁻¹ 由 {@link RulMath#normalInvCdf} 的 Acklam 有理逼近实现）。
 *
 * <h2>4. 非线性（β ≠ 1）时的时间换算</h2>
 * 令 Λ 尺度上的剩余寿命为 T_Λ ~ IG((w-x₀)/μ, (w-x₀)²/σ²)，物理时间尺度的剩余寿命为
 * <pre>
 *   RUL = Λ⁻¹(Λ(t_k) + T_Λ) - t_k = (t_k^β + T_Λ)^(1/β) - t_k
 * </pre>
 * 即用同一单调变换把 Λ 尺度结果映射回物理时间（t = Λ⁻¹(·)）。为便于与文献公式逐字对照，
 * 本实现同时输出 Λ 尺度均值 {@code rulMeanLambda = (w-x₀)/μ}（默认为返回值）与物理尺度
 * {@code rulMeanPhysical}（见 {@link #computeRul}）。
 *
 * @author PHM
 */
@Slf4j
@Component
public class WienerProcessModel implements RulModel {

    /** 线性 Wiener 过程标识 */
    public static final String CODE_WIENER = "WIENER";
    /** 非线性 Wiener 过程标识 */
    public static final String CODE_WIENER_NONLINEAR = "WIENER_NONLINEAR";

    /** β 搜索下界 */
    public static final double BETA_MIN = 0.2D;
    /** β 搜索上界 */
    public static final double BETA_MAX = 3.0D;
    /** 网格搜索粒度 */
    private static final int BETA_GRID_SIZE = 40;
    /** 逆高斯抽样次数（用于生成解析分位数并与数值求根互相校验） */
    private static final int SAMPLE_COUNT = 20000;
    /** 固定随机种子，保证同一输入结果可复现 */
    private static final long RANDOM_SEED = 20261014L;

    /** 是否为非线性模式（由无参构造为 true；线性实例见 {@link #linear()}） */
    private final boolean nonlinear;

    /**
     * 默认构造：非线性 Wiener 过程（{@code WIENER_NONLINEAR}），β 由数据估计。
     */
    public WienerProcessModel() {
        this(true);
    }

    /**
     * 构造。
     *
     * @param nonlinear true 表示 β 由数据估计；false 表示固定 β = 1（线性 Wiener 过程）
     */
    public WienerProcessModel(boolean nonlinear) {
        this.nonlinear = nonlinear;
    }

    /**
     * 创建线性 Wiener 过程实例（β = 1）。
     *
     * @return 线性模型实例
     */
    public static WienerProcessModel linear() {
        return new WienerProcessModel(false);
    }

    /**
     * 创建非线性 Wiener 过程实例（β 由数据估计）。
     *
     * @return 非线性模型实例
     */
    public static WienerProcessModel nonLinear() {
        return new WienerProcessModel(true);
    }

    @Override
    public String getModelCode() {
        return nonlinear ? CODE_WIENER_NONLINEAR : CODE_WIENER;
    }

    @Override
    public String getModelName() {
        return nonlinear ? "非线性Wiener过程" : "Wiener过程";
    }

    // ==================================================================================
    // 拟合
    // ==================================================================================

    @Override
    public Fit fit(AlgoSeries series) {
        if (series == null || series.getValue() == null || series.getValue().length < 2) {
            throw new IllegalArgumentException("Wiener 过程拟合至少需要 2 个观测点");
        }
        RulValidation.series(series);
        int n = series.size();
        double[] t = new double[n];
        double[] x = new double[n];
        System.arraycopy(series.getTime(), 0, t, 0, n);
        System.arraycopy(series.getValue(), 0, x, 0, n);
        return fitInternal(t, x);
    }

    /**
     * 拟合的核心实现（t/x 已做长度对齐）。
     *
     * @param t 时间轴
     * @param x 退化量
     * @return 拟合结果
     */
    /** 中值滤波（窗口奇数，边界复制） */
    private static double[] medianFilter(double[] x, int win) {
        int w = Math.max(3, win | 1);
        int pad = w / 2;
        double[] out = new double[x.length];
        double[] buf = new double[w];
        for (int i = 0; i < x.length; i++) {
            for (int j = 0; j < w; j++) {
                int idx = Math.max(0, Math.min(x.length - 1, i - pad + j));
                buf[j] = x[idx];
            }
            Arrays.sort(buf);
            out[i] = buf[w / 2];
        }
        return out;
    }

    /** 非增步占比（1 表示完全单调不退） */
    private static double monotonicity(double[] x) {
        if (x.length < 2) {
            return 0.0D;
        }
        int ok = 0;
        for (int i = 1; i < x.length; i++) {
            if (x[i] >= x[i - 1] - 1.0e-9D) {
                ok++;
            }
        }
        return (double) ok / (x.length - 1);
    }

    /** Theil–Sen 稳健斜率：所有间隔≥n/20 点对斜率的中位数 */
    private static double theilSen(double[] t, double[] y) {
        int n = t.length;
        if (n < 3) {
            return 0.0D;
        }
        int gap = Math.max(1, n / 20);
        double[] slopes = new double[(n - gap) * (n - gap)];
        int k = 0;
        for (int i = 0; i < n - gap; i++) {
            for (int j = i + gap; j < n; j++) {
                double dt = t[j] - t[i];
                if (dt > 1.0e-12D) {
                    slopes[k++] = (y[j] - y[i]) / dt;
                }
            }
        }
        if (k == 0) {
            return 0.0D;
        }
        double[] s = Arrays.copyOf(slopes, k);
        Arrays.sort(s);
        return s[k / 2];
    }

    /** OLS 斜率 */
    private static double olsSlope(double[] t, double[] y) {
        int n = t.length;
        double mt = 0.0D;
        double my = 0.0D;
        for (int i = 0; i < n; i++) {
            mt += t[i];
            my += y[i];
        }
        mt /= n;
        my /= n;
        double num = 0.0D;
        double den = 0.0D;
        for (int i = 0; i < n; i++) {
            double dt = t[i] - mt;
            num += dt * (y[i] - my);
            den += dt * dt;
        }
        return den <= 0.0D ? 0.0D : num / den;
    }

    /** 趋势线在末端 t 处的值（截距取残差中位数，抗离群） */
    private static double trendAtEnd(double[] t, double[] y, double slope) {
        int n = t.length;
        double[] resid = new double[n];
        for (int i = 0; i < n; i++) {
            resid[i] = y[i] - slope * t[i];
        }
        Arrays.sort(resid);
        double intercept = resid[n / 2];
        return intercept + slope * t[n - 1];
    }

    /** 稳健残差尺度（MAD → σ） */
    private static double robustSigma(double[] t, double[] y, double slope) {
        int n = t.length;
        double[] resid = new double[n];
        for (int i = 0; i < n; i++) {
            resid[i] = y[i] - (y[0] + slope * (t[i] - t[0]));
        }
        double[] r = resid.clone();
        Arrays.sort(r);
        double med = r[n / 2];
        for (int i = 0; i < n; i++) {
            resid[i] = Math.abs(resid[i] - med);
        }
        Arrays.sort(resid);
        double mad = resid[n / 2];
        return Math.max(1.4826D * mad, 1.0e-9D);
    }

    /** 末端窗口中位数（当前水平，抗单点谷值） */
    private static double tailMedian(double[] x, int k) {
        int n = x.length;
        int m = Math.max(1, Math.min(k, n));
        double[] buf = Arrays.copyOfRange(x, n - m, n);
        Arrays.sort(buf);
        return buf[m / 2];
    }

    /** 填充 RUL=0 的分位数 */
    private static void fillZeroRul(Predict predict, String remark) {
        predict.setRulValue(0.0D);
        predict.setRulLower(0.0D);
        predict.setRulUpper(0.0D);
        Map<String, Double> pct = new LinkedHashMap<>();
        pct.put("p05", 0.0D);
        pct.put("p25", 0.0D);
        pct.put("p50", 0.0D);
        pct.put("p75", 0.0D);
        pct.put("p95", 0.0D);
        predict.setPercentiles(pct);
        predict.setRemark(remark);
    }

    public Fit fitInternal(double[] t, double[] x) {
        RulValidation.series(new AlgoSeries(t, x));
        int n = x.length;
        if (t.length != n) {
            throw new IllegalArgumentException("时间轴与退化量长度不一致");
        }
        // 1. 原始增量 + MLE（保持与论文公式/单测一致）
        double[] dx = new double[n - 1];
        for (int i = 1; i < n; i++) {
            dx[i - 1] = x[i] - x[i - 1];
        }
        double betaHat = nonlinear ? betaGridSearch(t, dx) : 1.0D;
        double[] est = estimateMuSigma(t, dx, betaHat);
        double muMle = est[0];
        double beta = betaHat;
        double mu = muMle;
        double sigma = Math.sqrt(Math.max(est[1], 1.0e-18D));
        double xTrend = x[n - 1];
        String method = nonlinear ? "mle-nonlinear" : "mle-linear";

        // 使用同一个增量似然估计漂移和扩散，不混用局部稳健斜率与全局MLE方差。

        Fit fit = new Fit();
        fit.setModelCode(getModelCode());
        fit.setMu(mu);
        fit.setSigma(sigma);
        fit.setBeta(beta);
        fit.setX0(xTrend);
        fit.setSampleCount(dx.length);
        double rss = 0.0D;
        for (int i = 0; i < dx.length; i++) {
            double resid = dx[i] - mu * lambdaIncrement(beta, t[i], t[i + 1]);
            rss += resid * resid;
        }
        fit.setResidualSumOfSquares(rss);
        fit.setNegativeLogLikelihood(negativeLogLikelihood(t, dx, beta));
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("mu", round(mu, 8));
        params.put("sigma", round(sigma, 8));
        params.put("beta", round(beta, 6));
        params.put("x0", round(xTrend, 6));
        params.put("x0RawLast", round(x[n - 1], 6));
        params.put("variance", round(sigma * sigma, 10));
        params.put("sampleCount", dx.length);
        params.put("method", method);
        params.put("muMle", Double.isFinite(muMle) ? round(muMle, 8) : null);
        params.put("betaMle", round(betaHat, 6));
        params.put("monotonicity", round(monotonicity(x), 4));
        fit.setParams(params);
        return fit;
    }

    /**
     * 一维 β 搜索：先粗网格定位，再用黄金分割精细搜索以降低陷入局部极小的风险。
     *
     * <p>目标函数为负对数似然 {@link #negativeLogLikelihood}（去掉与参数无关的常数项）。
     *
     * @param dt 时间增量
     * @param dx 退化增量
     * @return 最优 β ∈ [0.2, 3]
     */
    public double betaGridSearch(double[] t, double[] dx) {
        double best = Double.MAX_VALUE;
        double bestBeta = 1.0D;
        for (int i = 0; i <= BETA_GRID_SIZE; i++) {
            double beta = BETA_MIN + (BETA_MAX - BETA_MIN) * i / BETA_GRID_SIZE;
            double nll = negativeLogLikelihood(t, dx, beta);
            if (nll < best) {
                best = nll;
                bestBeta = beta;
            }
        }
        double step = (BETA_MAX - BETA_MIN) / BETA_GRID_SIZE;
        double lo = Math.max(BETA_MIN, bestBeta - step);
        double hi = Math.min(BETA_MAX, bestBeta + step);
        double refined = RulMath.goldenSectionMin(beta -> negativeLogLikelihood(t, dx, beta),
                lo, hi, 1.0e-4D);
        // 黄金分割结果不优于网格最优点时回退，保证 NLL 单调不升
        return negativeLogLikelihood(t, dx, refined) <= best ? refined : bestBeta;
    }

    /**
     * 给定 β 时的负对数似然（忽略与参数无关的常数 n/2·ln(2π)）。
     *
     * <pre>
     *   NLL(β) = 1/2·Σ ln(ΔΛ_i) + n/2·ln σ̂²(β)
     * </pre>
     * σ̂²(β) 取 MLE 形式（分母 n）：σ̂² = RSS(β)/n。
     *
     * @param t    绝对时间轴（长度 = dx.length + 1）
     * @param dx   退化增量
     * @param beta 非线性参数
     * @return 负对数似然
     */
    public double negativeLogLikelihood(double[] t, double[] dx, double beta) {
        requireAligned(t, dx);
        double[] est = estimateMuSigma(t, dx, beta);
        double sigma2 = Math.max(est[1], 1.0e-12D);
        double sumLogLambda = 0.0D;
        for (int i = 0; i < dx.length; i++) {
            sumLogLambda += Math.log(Math.max(lambdaIncrement(beta, t[i], t[i + 1]), 1.0e-12D));
        }
        double n = dx.length;
        return 0.5D * sumLogLambda + 0.5D * n * Math.log(sigma2);
    }

    /**
     * 给定 β 时用极大似然估计 μ 与 σ²。
     *
     * <pre>
     *   μ̂ = Σ Δx_i / Σ ΔΛ_i
     *   σ̂² = (1/n)·Σ (Δx_i - μ̂·ΔΛ_i)² / ΔΛ_i     （MLE，分母 n）
     * </pre>
     * 同时返回无偏估计（分母 n-1）供参考（下标 2）。
     *
     * @param t    绝对时间轴（长度 = dx.length + 1）
     * @param dx   退化增量
     * @param beta 非线性参数
     * @return {@code [mu, sigma2Mle, sigma2Unbiased, cHat]}
     */
    public double[] estimateMuSigma(double[] t, double[] dx, double beta) {
        requireAligned(t, dx);
        int n = dx.length;
        double sumDx = 0.0D;  // Σ Δx_i
        double cHat = 0.0D;   // ĉ = Σ ΔΛ_i
        for (int i = 0; i < n; i++) {
            double dLambda = lambdaIncrement(beta, t[i], t[i + 1]);
            sumDx += dx[i];
            cHat += dLambda;
        }
        // Δx_i = μ·ΔΛ_i + σ·√ΔΛ_i·ε：对 μ 求导时方差项约掉，MLE 是 **ΣΔx/ΣΔΛ**。
        // 旧实现用 ΣΔx·ΔΛ/ΣΔΛ（加权最小二乘），在 ΔΛ 随时间变化时有系统偏差。
        double mu = RulMath.safeDiv(sumDx, cHat, 0.0D);
        double rssWeighted = 0.0D;
        for (int i = 0; i < n; i++) {
            double dLambda = Math.max(lambdaIncrement(beta, t[i], t[i + 1]), 1.0e-12D);
            double resid = dx[i] - mu * dLambda;
            rssWeighted += resid * resid / dLambda;
        }
        double sigma2Mle = rssWeighted / Math.max(n, 1);
        double sigma2Unbiased = n > 1 ? rssWeighted / (n - 1.0D) : sigma2Mle;
        return new double[]{mu, sigma2Mle, sigma2Unbiased, cHat};
    }

    /** 校验时间轴与增量数组对齐：t.length == dx.length + 1 */
    private static void requireAligned(double[] t, double[] dx) {
        if (t == null || dx == null || t.length != dx.length + 1) {
            throw new IllegalArgumentException(
                    "时间轴长度必须等于退化增量长度 + 1（t=" + (t == null ? "null" : t.length)
                            + ", dx=" + (dx == null ? "null" : dx.length) + "）");
        }
    }

    /** Λ(t) = t^β（含 t ≤ 0 保护） */
    private static double lambda(double beta, double t) {
        if (t <= 0.0D) {
            return 0.0D;
        }
        return Math.pow(t, beta);
    }

    /**
     * ΔΛ_i = Λ(t_i) − Λ(t_{i−1})。
     *
     * <p><b>必须用绝对时间</b>：Λ(t)=t^β 是非线性时间变换，增量不是 {@code Δt^β}。
     * 旧实现在这里接收的是时间增量，导致 ΔΛ 恒等于 1、β 不可辨识（拟合落到边界，
     * μ 被放大数十倍），Java 统计线的 RUL 会因此系统性失真。
     */
    private static double lambdaIncrement(double beta, double tPrev, double tNow) {
        if (tNow <= tPrev) {
            return 0.0D;
        }
        return Math.max(lambda(beta, tNow) - lambda(beta, tPrev), 0.0D);
    }

    // ==================================================================================
    // 预测
    // ==================================================================================

    @Override
    public Predict predict(PredictRequest request) {
        if (request == null || request.getSeries() == null) {
            throw new IllegalArgumentException("Wiener 过程预测需要退化序列");
        }
        Fit fit = fit(request.getSeries());
        return computeRul(fit, request);
    }

    /**
     * 由拟合结果计算剩余寿命分布、分位数与预测曲线。
     *
     * @param fit     拟合结果
     * @param request 预测请求
     * @return 预测结果
     */
    public Predict computeRul(Fit fit, PredictRequest request) {
        RulValidation.request(request);
        int n = fit.getSampleCount() + 1;
        AlgoSeries series = request.getSeries();
        double[] t = new double[n];
        double[] x = new double[n];
        System.arraycopy(series.getTime(), 0, t, 0, n);
        System.arraycopy(series.getValue(), 0, x, 0, n);

        double beta = fit.getBeta();
        double mu = fit.getMu();
        double sigma = fit.getSigma();
        double w = request.getThreshold();
        double tk = t[n - 1];
        double xRawLast = x[n - 1];
        // 用拟合趋势在 t_k 的值算到阈值的距离，而不是最后一个原始点（可能是噪声谷值）
        double xk = fit.getX0();
        double confidence = request.getConfidence() > 0.0D && request.getConfidence() < 1.0D
                ? request.getConfidence() : 0.9D;
        double zAlpha = RulMath.normalInvCdf(0.5D + confidence / 2.0D);

        Predict predict = new Predict();
        predict.setRulUnit(series.getUnit() == null ? "DAY" : series.getUnit());
        predict.setConfidence(confidence);
        predict.setCurrentValue(xRawLast);
        predict.setThreshold(w);
        predict.setHistoryTime(t);
        predict.setHistoryValue(x);
        predict.setHorizonSteps(horizonSteps(request.getHorizonDays(), series.getUnit()));
        predict.setParams(new LinkedHashMap<>(fit.getParams()));
        Map<String, Object> params = predict.getParams();
        params.put("threshold", round(w, 6));
        params.put("confidence", confidence);
        params.put("zAlpha", round(zAlpha, 6));
        params.put("xTrend", round(xk, 6));
        params.put("xRawLast", round(xRawLast, 6));

        double remaining = w - xk;
        // 情况 A1：趋势值已达到阈值 ⇒ 已失效，RUL=0
        if (remaining <= 0.0D) {
            fillZeroRul(predict, "趋势值已达到/超过失效阈值，判定为已失效");
            buildCurve(predict, beta, 0.0D, sigma, tk, xk, w, confidence,
                    Math.max(predict.getHorizonSteps(), 30), false);
            return predict;
        }
        if (!Double.isFinite(mu) || mu <= 0.0D) {
            throw new IllegalArgumentException("RUL不可估计：未观测到正退化漂移，禁止返回人为封顶寿命");
        }
        if (!(beta > 0.0D) || !Double.isFinite(beta) || sigma < 0 || !Double.isFinite(sigma)) {
            throw new IllegalArgumentException("无效的Wiener参数");
        }
        double m = remaining / mu; // 变换时间的均值，不是物理RUL
        double v = remaining * sigma * sigma / (mu * mu * mu); // Var[T] = (w-x₀)σ²/μ³
        if(!Double.isFinite(m) || !Double.isFinite(v))
            throw new IllegalArgumentException("RUL数值范围不可辨识，请补充有效退化观测");
        double cv = m > 0.0D ? Math.sqrt(Math.max(v, 0.0D)) / m : 0.0D;

        // 分位数：逆高斯（变差系数足够大时）或正态近似
        double[] probs = {0.05D, 0.25D, 0.5D, 0.75D, 0.95D};
        String[] names = {"p05", "p25", "p50", "p75", "p95"};
        Map<String, Double> percentiles = new LinkedHashMap<>();
        for (int i = 0; i < probs.length; i++) {
            percentiles.put(names[i], toPhysicalTime(tk, beta, quantileLambda(probs[i], m, v, cv)));
        }
        predict.setPercentiles(percentiles);
        double lowerQ = 0.5D - confidence / 2.0D;
        double upperQ = 0.5D + confidence / 2.0D;
        predict.setRulLower(toPhysicalTime(tk, beta, quantileLambda(lowerQ, m, v, cv)));
        predict.setRulUpper(toPhysicalTime(tk, beta, quantileLambda(upperQ, m, v, cv)));
        // 单调变换保持分位数：物理时间中位数可直接由Λ时间中位数映射。
        predict.setRulValue(percentiles.get("p50"));
        params.put("pointEstimator", "MEDIAN_PHYSICAL");
        params.put("rulMeanLambda", m);
        params.put("rulStdLambda", Math.sqrt(Math.max(v, 0.0D)));
        params.put("lambdaTk", lambda(beta, tk));
        params.put("intervalScope", "conditional-on-fitted-parameters; not calibrated");
        StringBuilder remark = new StringBuilder();
        remark.append(String.format("由 %d 个观测点估计 μ=%.6g、σ=%.6g、β=%.3f，",
                fit.getSampleCount(), mu, sigma, beta));
        remark.append(String.format("按逆高斯首达时间分布给出 %.0f%% 置信区间 [%.1f, %.1f]",
                confidence * 100.0D, predict.getRulLower(), predict.getRulUpper()));
        predict.setRemark(remark.toString());

        buildCurve(predict, beta, mu, sigma, tk, xk, w, confidence, predict.getHorizonSteps(), true);
        return predict;
    }

    /**
     * 计算 Λ 尺度剩余寿命分位数。
     *
     * <p>变差系数 cv = √Var/E &lt; 0.3 时逆高斯分布近似正态，采用正态近似
     * {@code m + z_α·√v}（z_α 由 Acklam 逼近）；否则对逆高斯 CDF 做二分数值求根
     * （见 {@link RulMath#invGaussQuantile}），避免小 shape 参数下的收敛问题。
     *
     * @param p 概率
     * @param m 均值
     * @param v 方差
     * @param cv 变差系数
     * @return 分位数（≥ 0）
     */
    public double quantileLambda(double p, double m, double v, double cv) {
        if (v <= 0.0D) return m;
        return RulMath.invGaussQuantile(p, m, m * m * m / v);
    }

    /** 将Λ时间增量映射回物理时间；log1p/expm1避免大tk、小增量相减消失。 */
    public static double toPhysicalTime(double tk, double beta, double deltaLambda) {
        if (!Double.isFinite(tk) || tk < 0 || !Double.isFinite(beta) || beta <= 0
                || !Double.isFinite(deltaLambda) || deltaLambda < 0)
            throw new IllegalArgumentException("无效的时间变换输入");
        if (beta == 1.0D) return deltaLambda;
        double result = tk == 0.0D ? Math.pow(deltaLambda, 1.0D / beta)
                : tk * Math.expm1(Math.log1p(deltaLambda / Math.pow(tk, beta)) / beta);
        if (!Double.isFinite(result)) throw new IllegalArgumentException("物理RUL超出数值范围");
        return result;
    }

    /**
     * 从 IG(m, m³/v) 抽样 RUL（Λ 尺度），用于分位数交叉校验。
     *
     * @param m      均值
     * @param v      方差
     * @param count  抽样次数
     * @param seed   随机种子
     * @return 样本数组
     */
    public double[] sampleRulLambda(double m, double v, int count, long seed) {
        Random rnd = new Random(seed);
        double shape = v > 0.0D ? m * m * m / v : Double.POSITIVE_INFINITY;
        double[] out = new double[count];
        for (int i = 0; i < count; i++) {
            out[i] = RulMath.sampleInvGauss(m, shape, rnd);
        }
        return out;
    }

    /**
     * 组装预测曲线：均值轨迹 x(t) = x_k + μ·(Λ(t) - Λ(t_k))，
     * 上下界 = 均值轨迹 ± z_α·σ·√(Λ(t) - Λ(t_k))（Wiener 过程方差 σ²Λ）。
     *
     * @param predict    预测结果（原地写曲线字段）
     * @param beta       β
     * @param mu         μ
     * @param sigma      σ
     * @param tk         当前时刻
     * @param xk         当前退化量
     * @param w          阈值
     * @param confidence 置信水平
     * @param steps      外推步数
     * @param appendNow  是否在曲线首位追加当前点，使曲线与历史轨迹无缝衔接
     */
    private void buildCurve(Predict predict, double beta, double mu, double sigma,
                            double tk, double xk, double w, double confidence,
                            int steps, boolean appendNow) {
        double z = RulMath.normalInvCdf(0.5D + confidence / 2.0D);
        int total = appendNow ? steps + 1 : steps;
        double[] ct = new double[total];
        double[] cm = new double[total];
        double[] cl = new double[total];
        double[] cu = new double[total];
        double lambdaTk = lambda(beta, tk);
        double step = 1.0D;
        for (int i = 0; i < total; i++) {
            double tt = tk + (appendNow ? i : i + 1) * step;
            double dLambda = Math.max(lambda(beta, tt) - lambdaTk, 0.0D);
            double mean = xk + mu * dLambda;
            double std = sigma * Math.sqrt(dLambda);
            ct[i] = tt;
            cm[i] = mean;
            cl[i] = Math.max(0.0D, mean - z * std);
            cu[i] = mean + z * std;
        }
        predict.setPredictTime(ct);
        predict.setPredictMean(cm);
        predict.setPredictLower(cl);
        predict.setPredictUpper(cu);
    }

    /**
     * 依据时间单位推算预测曲线的外推步数（每步 1 个时间单位）。
     *
     * @param horizonDays 预测视界（天）
     * @param unit        时间单位
     * @return 外推步数，默认 365
     */
    private static int horizonSteps(Integer horizonDays, String unit) {
        int h = horizonDays == null || horizonDays <= 0 ? 365 : horizonDays;
        if ("HOUR".equalsIgnoreCase(unit)) {
            return Math.min(h * 24, 8760);
        }
        if ("CYCLE".equalsIgnoreCase(unit)) {
            return Math.min(h, 500);
        }
        return Math.min(h, 1095);
    }

    /** 保留小数位 */
    private static double round(double v, int scale) {
        if (!Double.isFinite(v)) {
            return v;
        }
        double f = Math.pow(10.0D, scale);
        return Math.round(v * f) / f;
    }

}
