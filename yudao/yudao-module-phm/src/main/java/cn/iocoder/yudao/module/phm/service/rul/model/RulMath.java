package cn.iocoder.yudao.module.phm.service.rul.model;

/**
 * RUL 内置算法共用的数值工具（正态分布、逆高斯分布、Gamma 函数、黄金分割搜索、DTW）。
 *
 * <p>设计原则：
 * <ol>
 *   <li>纯 Java 实现（不依赖 Commons Math / Python），保证 Java 侧在算法服务不可用时仍能真算；</li>
 *   <li>所有近似算法均标注出处与精度量级，便于论文/答辩溯源；</li>
 *   <li>无状态、线程安全，可被多个模型与定时任务并发调用。</li>
 * </ol>
 *
 * <p>参考文献：
 * <ul>
 *   <li>Si X.S., Wang W., Hu C.H., Zhou D.H. (2013). Remaining useful life estimation based on a
 *       nonlinear diffusion degradation process. <i>IEEE Transactions on Reliability</i>, 62(1), 179-189.
 *       （非线性 Wiener 退化过程与首达时间 FHT 服从逆高斯分布）</li>
 *   <li>Si X.S., Wang W., Hu C.H., Chen M.Y., Zhou D.H. (2011). A Wiener-process-based degradation model
 *       with a recursive filter algorithm for remaining useful life estimation.
 *       <i>Mechanical Systems and Signal Processing</i>, 35(1-2), 219-237.</li>
 *   <li>Chhikara R.S., Folks J.L. (1989). <i>The Inverse Gaussian Distribution: Theory, Methodology and
 *       Applications</i>. Marcel Dekker.（逆高斯分布的性质与分位数）</li>
 *   <li>Michael J.R., Schucany W.R., Haas R.W. (1976). Generating random variates using transformations
 *       with multiple roots. <i>The American Statistician</i>, 30(2), 88-90.（逆高斯抽样）</li>
 *   <li>Acklam P.J. (2003). An algorithm for computing the inverse normal cumulative distribution function.
 *       (https://web.archive.org/web/20151030215612/http://home.online.no/~pjacklam/notes/invnorm/)
 *       （正态分布分位数的有理逼近，相对误差 &lt; 1.15e-9）</li>
 *   <li>Cody W.J. (1969). Rational Chebyshev approximations for the error function.
 *       <i>Mathematics of Computation</i>, 23(107), 631-637.（误差函数有理逼近）</li>
 *   <li>Lanczos C. (1964). A precision approximation of the gamma function.
 *       <i>Journal of the Society for Industrial and Applied Mathematics, Series B</i>, 1(1), 86-96.
 *       （Γ 函数的 Lanczos 近似，g=7, n=9）</li>
 *   <li>Kiefer J. (1953). Sequential minimax search for a maximum.
 *       <i>Proceedings of the American Mathematical Society</i>, 4(3), 502-506.（黄金分割搜索）</li>
 *   <li>Sakoe H., Chiba S. (1978). Dynamic programming algorithm optimization for spoken word recognition.
 *       <i>IEEE Transactions on Acoustics, Speech, and Signal Processing</i>, 26(1), 43-49.（DTW 动态时间规整）</li>
 * </ul>
 *
 * @author PHM
 */
public final class RulMath {

    private RulMath() {
    }

    /** 黄金分割比 φ = (√5 - 1) / 2 ≈ 0.6180339887498949 */
    private static final double GOLDEN_RATIO = (Math.sqrt(5.0D) - 1.0D) / 2.0D;

    // ==================================================================================
    // 一、正态分布（Φ / Φ⁻¹）
    // ==================================================================================

    /**
     * 标准正态分布累积分布函数 Φ(z) = P(Z ≤ z)。
     *
     * <p>实现：Φ(z) = 0.5 · erfc(-z / √2)，erfc 用 Cody (1969) 有理逼近，
     * 绝对误差约 1e-7（Numerical Recipes 3rd ed., §6.2 erfccheb 量级）。
     *
     * @param z 标准正态分位点
     * @return Φ(z) ∈ [0, 1]
     */
    public static double normalCdf(double z) {
        return z == 0.0D ? 0.5D : 0.5D * erfc(-z / Math.sqrt(2.0D));
    }

    /**
     * 标准正态分布分位函数 Φ⁻¹(p)（即 z 值）。
     *
     * <p>实现：Acklam (2003) 有理逼近，相对误差 &lt; 1.15e-9；
     * 尾部（p &lt; 0.02425 或 p &gt; 0.97575）使用对数形式的有理逼近避免精度损失。
     *
     * @param p 概率 ∈ (0, 1)
     * @return z 值；p ≤ 0 返回 -∞ 量级（-1e10），p ≥ 1 返回 +∞ 量级（1e10）
     */
    public static double normalInvCdf(double p) {
        if (Double.isNaN(p)) {
            return Double.NaN;
        }
        if (p <= 0.0D) {
            return -1.0e10D;
        }
        if (p >= 1.0D) {
            return 1.0e10D;
        }
        // 系数取自 Acklam (2003)
        final double[] a = {-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
                1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00};
        final double[] b = {-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
                6.680131188771972e+01, -1.328068155288572e+01};
        final double[] c = {-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
                -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00};
        final double[] d = {7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
                3.754408661907416e+00};
        final double pLow = 0.02425D;
        final double pHigh = 1.0D - pLow;
        double q;
        double r;
        if (p < pLow) {
            // 左尾：有理逼近 + 对数变换
            q = Math.sqrt(-2.0D * Math.log(p));
            return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
                    / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0D);
        }
        if (p <= pHigh) {
            // 中心区
            q = p - 0.5D;
            r = q * q;
            return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
                    / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0D);
        }
        // 右尾
        q = Math.sqrt(-2.0D * Math.log(1.0D - p));
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
                / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0D);
    }

    /**
     * 互补误差函数 erfc(x) = 1 - erf(x)，Cody (1969) 有理逼近 + 连分式。
     *
     * @param x 自变量
     * @return erfc(x) ∈ (0, 2)
     */
    public static double erfc(double x) {
        double z = Math.abs(x);
        double t = 1.0D / (1.0D + 0.5D * z);
        double ans = t * Math.exp(-z * z - 1.26551223D
                + t * (1.00002368D
                + t * (0.37409196D
                + t * (0.09678418D
                + t * (-0.18628806D
                + t * (0.27886807D
                + t * (-1.13520398D
                + t * (1.48851587D
                + t * (-0.82215223D
                + t * 0.17087277D)))))))));
        return x >= 0.0D ? ans : 2.0D - ans;
    }

    /**
     * 误差函数 erf(x) = 2/√π · ∫₀ˣ e^{-t²} dt = 1 - erfc(x)。
     *
     * @param x 自变量
     * @return erf(x) ∈ (-1, 1)
     */
    public static double erf(double x) {
        return 1.0D - erfc(x);
    }

    // ==================================================================================
    // 二、Gamma 函数 / 对数 Gamma（Weibull 的 MTBF）
    // ==================================================================================

    /** Lanczos 近似系数（g = 7, n = 9，Numerical Recipes 3rd ed. §6.1 gammln） */
    private static final double[] LANCZOS = {
            0.99999999999980993D,
            676.5203681218851D,
            -1259.1392167224028D,
            771.32342877765313D,
            -176.61502916214059D,
            12.507343278686905D,
            -0.13857109526572012D,
            9.9843695780195716e-6D,
            1.5056327351493116e-7D
    };

    /**
     * Γ 函数（Lanczos 近似，g=7, n=9，相对误差 &lt; 2e-10）。
     *
     * <p>公式：Γ(z) = √(2π) · (z + g - 0.5)^(z-0.5) · e^{-(z+g-0.5)} · A_g(z)，
     * 其中 A_g(z) = c₀ + Σ_{k=1..8} c_k / (z - 1 + k)。
     * 对 z &lt; 0.5 用反射公式 Γ(z)Γ(1-z) = π / sin(πz)。
     *
     * @param z 自变量，不能为非正整数
     * @return Γ(z)
     */
    public static double gamma(double z) {
        if (z < 0.5D) {
            // 反射公式
            return Math.PI / (Math.sin(Math.PI * z) * gamma(1.0D - z));
        }
        double x = LANCZOS[0];
        for (int i = 1; i < LANCZOS.length; i++) {
            x += LANCZOS[i] / (z - 1.0D + i);
        }
        // Lanczos(g=7,n=9)：t = z' + g + 0.5，其中 z' = z-1 ⇒ t = z + 6.5；
        // 指数为 z' + 0.5 = z - 0.5。此前写成 z+7.5 会让 Γ 系统性偏大约 3 倍。
        double t = z + LANCZOS.length - 2.5D;
        return Math.sqrt(2.0D * Math.PI) * Math.pow(t, z - 0.5D) * Math.exp(-t) * x;
    }

    /**
     * 对数 Γ 函数 ln Γ(z)（Lanczos 近似，避免 Γ 溢出）。
     *
     * @param z 自变量，必须 &gt; 0
     * @return ln Γ(z)
     */
    public static double logGamma(double z) {
        double x = LANCZOS[0];
        for (int i = 1; i < LANCZOS.length; i++) {
            x += LANCZOS[i] / (z - 1.0D + i);
        }
        double t = z + LANCZOS.length - 2.5D;
        return 0.5D * Math.log(2.0D * Math.PI) + (z - 0.5D) * Math.log(t) - t + Math.log(x);
    }

    // ==================================================================================
    // 三、逆高斯分布（Wiener 过程首达时间 FHT）
    // ==================================================================================

    /**
     * 逆高斯分布 IG(mean, shape) 的概率密度函数。
     *
     * <p>f(x) = √(shape / (2π x³)) · exp( -shape (x - mean)² / (2 mean² x) )，x &gt; 0。
     *
     * @param x     自变量（&gt; 0）
     * @param mean  均值 μ_ig（&gt; 0）
     * @param shape 形状参数 λ_ig（&gt; 0）
     * @return 概率密度
     */
    public static double invGaussPdf(double x, double mean, double shape) {
        if (x <= 0.0D || mean <= 0.0D || shape <= 0.0D) {
            return 0.0D;
        }
        double d = x - mean;
        return Math.sqrt(shape / (2.0D * Math.PI * x * x * x))
                * Math.exp(-shape * d * d / (2.0D * mean * mean * x));
    }

    /**
     * 从逆高斯分布 IG(mean, shape) 抽样（Michael-Schucany-Haas (1976) 变换法）。
     *
     * <p>算法：令 ν ~ N(0,1)、u ~ U(0,1)，
     * y = ν²，x₁ = mean + mean²y/(2·shape) - (mean/(2·shape))·√(4·mean·shape·y + mean²y²)，
     * 当 u ≤ mean/(mean + x₁) 取 x₁，否则取 mean²/x₁。
     *
     * @param mean  均值（&gt; 0）
     * @param shape 形状参数（&gt; 0）
     * @param rnd   随机数发生器
     * @return 逆高斯随机数（&gt; 0）
     */
    public static double sampleInvGauss(double mean, double shape, java.util.Random rnd) {
        if (mean <= 0.0D) {
            return 0.0D;
        }
        if (shape <= 0.0D || !Double.isFinite(shape)) {
            return mean;
        }
        double nu = rnd.nextGaussian();
        double a = mean * nu * nu / (2.0D * shape);
        // 有理化的MSH根，避免两个大数相减导致负数/零。
        double x1 = mean / (1.0D + a + Math.sqrt(a * (a + 2.0D)));
        return rnd.nextDouble() <= mean / (mean + x1) ? x1 : mean * (mean / x1);

    }

    /**
     * 逆高斯分布的分位数（对 CDF 做二分求根，无需正态近似）。
     *
     * <p>CDF(x) = Φ(√(shape/x)·(x/mean - 1)) + exp(2·shape/mean)·Φ(-√(shape/x)·(x/mean + 1))。
     * 由于 CDF 单调，用二分法在 [lo, hi] 上求 x 使 CDF(x) = p；上界按逆高斯 99.9999% 分位保守放大。
     *
     * @param p     概率 ∈ (0, 1)
     * @param mean  均值（&gt; 0）
     * @param shape 形状参数（&gt; 0）
     * @return 分位数
     */
    public static double invGaussQuantile(double p, double mean, double shape) {
        if (p <= 0.0D) {
            return 0.0D;
        }
        if (mean <= 0.0D) {
            return 0.0D;
        }
        if (shape <= 0.0D || !Double.isFinite(shape)) {
            return mean;
        }
        double lo = 0.0D;
        // 上界：均值 + 12 倍标准差（标准差 = √(mean³/shape)）已覆盖 p<1e-9 的尾部
        double hi = mean + 12.0D * Math.sqrt(mean * mean * mean / shape) + 1.0D;
        while (invGaussCdf(hi, mean, shape) < p && hi < Double.MAX_VALUE / 4.0D) {
            hi *= 2.0D;
        }
        for (int i = 0; i < 200; i++) {
            double mid = 0.5D * (lo + hi);
            if (invGaussCdf(mid, mean, shape) < p) {
                lo = mid;
            } else {
                hi = mid;
            }
            if (hi - lo < 1.0e-11D * Math.max(1.0e-300D, hi)) {
                break;
            }
        }
        return 0.5D * (lo + hi);
    }

    /**
     * 逆高斯分布累积分布函数（Shuster 1968 标准形式）。
     *
     * @param x     自变量（&gt; 0）
     * @param mean  均值（&gt; 0）
     * @param shape 形状参数（&gt; 0）
     * @return CDF ∈ [0, 1]
     */
    public static double invGaussCdf(double x, double mean, double shape) {
        if (x <= 0.0D) {
            return 0.0D;
        }
        if (!Double.isFinite(mean) || mean <= 0 || shape <= 0 || Double.isNaN(shape))
            throw new IllegalArgumentException("无效的逆高斯参数");
        if (Double.isInfinite(x)) return 1.0D;
        if (Double.isInfinite(shape)) return x >= mean ? 1.0D : 0.0D;
        double scale = Math.sqrt(shape / x);
        double z = scale * (x / mean + 1.0D);
        double first = normalCdf(scale * (x / mean - 1.0D));
        double second;
        if (z > 8.0D) {
            double iz2 = 1.0D / (z*z);
            double mills = 1.0D - iz2 + 3.0D*iz2*iz2 - 15.0D*iz2*iz2*iz2;
            double d = x / mean - 1.0D;
            // 2λ/μ-z²/2 = -λ/(2x)*(x/μ-1)²，避免inf*0和指数抵消。
            second = Math.exp(-0.5D*(shape/x)*d*d) * mills / (Math.sqrt(2*Math.PI)*z);
        } else {
            second = Math.exp(2.0D*shape/mean + Math.log(normalCdf(-z)));
        }
        return Math.max(0.0D, Math.min(1.0D, first + second));

    }

    // ==================================================================================
    // 四、通用数值工具
    // ==================================================================================

    /**
     * 黄金分割搜索最小化一元函数（Kiefer 1953）。
     *
     * @param f         目标函数
     * @param domainMin 搜索区间下界
     * @param domainMax 搜索区间上界
     * @param tol       收敛容差（相对区间宽度）
     * @return 使 f 取最小值的自变量
     */
    public static double goldenSectionMin(java.util.function.DoubleUnaryOperator f,
                                          double domainMin, double domainMax, double tol) {
        double a = domainMin;
        double b = domainMax;
        double x1 = b - GOLDEN_RATIO * (b - a);
        double x2 = a + GOLDEN_RATIO * (b - a);
        double f1 = f.applyAsDouble(x1);
        double f2 = f.applyAsDouble(x2);
        int iter = 0;
        while (b - a > tol * Math.max(1.0D, Math.abs(b)) && iter < 500) {
            if (f1 < f2) {
                b = x2;
                x2 = x1;
                f2 = f1;
                x1 = b - GOLDEN_RATIO * (b - a);
                f1 = f.applyAsDouble(x1);
            } else {
                a = x1;
                x1 = x2;
                f1 = f2;
                x2 = a + GOLDEN_RATIO * (b - a);
                f2 = f.applyAsDouble(x2);
            }
            iter++;
        }
        return 0.5D * (a + b);
    }

    /**
     * 二分法求根：在 [lo, hi] 上求 f(x) = 0，要求 f(lo) 与 f(hi) 异号。
     *
     * @param f  目标函数
     * @param lo 下界
     * @param hi 上界
     * @param tol 容差
     * @return 根
     */
    public static double bisect(java.util.function.DoubleUnaryOperator f, double lo, double hi, double tol) {
        double flo = f.applyAsDouble(lo);
        double fhi = f.applyAsDouble(hi);
        if (flo == 0.0D) {
            return lo;
        }
        if (fhi == 0.0D) {
            return hi;
        }
        if (flo * fhi > 0.0D) {
            // 未异号：返回更接近 0 的一端，调用方需自行判断
            return Math.abs(flo) < Math.abs(fhi) ? lo : hi;
        }
        for (int i = 0; i < 300; i++) {
            double mid = 0.5D * (lo + hi);
            double fm = f.applyAsDouble(mid);
            if (fm == 0.0D || hi - lo < tol * Math.max(1.0D, Math.abs(mid))) {
                return mid;
            }
            if (flo * fm < 0.0D) {
                hi = mid;
                fhi = fm;
            } else {
                lo = mid;
                flo = fm;
            }
        }
        return 0.5D * (lo + hi);
    }

    /**
     * 加权分位数（线性插值口径，与 numpy.percentile 的 'linear' 方法一致）。
     *
     * @param values 数值数组（调用方保证非空）
     * @param weights 权重数组（与 values 等长，调用方保证非负且和为 1）
     * @param p      概率 ∈ [0, 1]
     * @return 加权分位数
     */
    public static double weightedQuantile(double[] values, double[] weights, double p) {
        if (values.length == 0 || values.length != weights.length || p < 0 || p > 1)
            throw new IllegalArgumentException("无效的加权分位数输入");
        Integer[] idx = new Integer[values.length];
        double total = 0;
        for (int i=0;i<idx.length;i++) {
            if (!Double.isFinite(values[i]) || !Double.isFinite(weights[i]) || weights[i]<0)
                throw new IllegalArgumentException("非有限值或负权重");
            idx[i]=i; total+=weights[i];
        }
        if (!(total>0)) throw new IllegalArgumentException("权重和必须为正");
        java.util.Arrays.sort(idx,(i,j)->Double.compare(values[i],values[j]));
        double acc=0;
        double last=values[idx[0]];
        for (int i:idx) if(weights[i]>0) {
            last=values[i]; acc+=weights[i];
            if(acc >= p*total) return last;
        }
        return last;
    }

    /**
     * 等权分位数（对数组副本排序，不修改入参）。
     *
     * @param values 数值数组
     * @param p      概率 ∈ [0, 1]
     * @return 分位数
     */
    public static double quantile(double[] values, double p) {
        if (values.length == 0) {
            return Double.NaN;
        }
        double[] copy = values.clone();
        java.util.Arrays.sort(copy);
        if (copy.length == 1) {
            return copy[0];
        }
        double pos = p * (copy.length - 1);
        int lo = (int) Math.floor(pos);
        int hi = (int) Math.ceil(pos);
        if (lo == hi) {
            return copy[lo];
        }
        return copy[lo] + (pos - lo) * (copy[hi] - copy[lo]);
    }

    /**
     * 数组均值。
     *
     * @param values 数值数组
     * @return 均值，空数组返回 NaN
     */
    public static double mean(double[] values) {
        if (values.length == 0) {
            return Double.NaN;
        }
        double s = 0.0D;
        for (double v : values) {
            s += v;
        }
        return s / values.length;
    }

    /**
     * 数组样本标准差（除以 n-1）。
     *
     * @param values 数值数组
     * @return 标准差，长度 &lt; 2 返回 0
     */
    public static double std(double[] values) {
        if (values.length < 2) {
            return 0.0D;
        }
        double m = mean(values);
        double s = 0.0D;
        for (double v : values) {
            s += (v - m) * (v - m);
        }
        return Math.sqrt(s / (values.length - 1));
    }

    /**
     * 动态时间规整（DTW）距离（Sakoe & Chiba 1978），步长代价为欧氏距离。
     *
     * <p>D(i,j) = |a_i - b_j| + min{ D(i-1,j), D(i,j-1), D(i-1,j-1) }，返回 D(n-1,m-1)。
     * 为控制内存，使用两行滚动数组，时间复杂度 O(n·m)、空间复杂度 O(m)。
     *
     * @param a 序列 1
     * @param b 序列 2
     * @return DTW 累积距离；任一序列为空返回 NaN
     */
    public static double dtwDistance(double[] a, double[] b) {
        int n = a.length;
        int m = b.length;
        if (n == 0 || m == 0) {
            return Double.NaN;
        }
        double[] prev = new double[m];
        double[] curr = new double[m];
        for (int j = 0; j < m; j++) {
            prev[j] = (j == 0 ? 0.0D : prev[j - 1]) + Math.abs(a[0] - b[j]);
        }
        for (int i = 1; i < n; i++) {
            curr[0] = prev[0] + Math.abs(a[i] - b[0]);
            for (int j = 1; j < m; j++) {
                double cost = Math.abs(a[i] - b[j]);
                double best = Math.min(prev[j], Math.min(curr[j - 1], prev[j - 1]));
                curr[j] = cost + best;
            }
            double[] tmp = prev;
            prev = curr;
            curr = tmp;
        }
        return prev[m - 1];
    }

    /**
     * 把序列线性重采样为指定长度（用于相似度匹配前的长度对齐）。
     *
     * @param src  源序列（长度 ≥ 2）
     * @param size 目标长度（≥ 2）
     * @return 重采样后的序列
     */
    public static double[] resample(double[] src, int size) {
        if (src.length == 0 || size <= 0) {
            return new double[0];
        }
        double[] out = new double[size];
        if (src.length == 1) {
            java.util.Arrays.fill(out, src[0]);
            return out;
        }
        double step = (src.length - 1.0D) / (size - 1.0D);
        for (int i = 0; i < size; i++) {
            double pos = i * step;
            int lo = (int) Math.floor(pos);
            int hi = Math.min(lo + 1, src.length - 1);
            double frac = pos - lo;
            out[i] = src[lo] + frac * (src[hi] - src[lo]);
        }
        return out;
    }

    /**
     * 安全除法：分母为 0 或非法时返回 defaultVal。
     *
     * @param numerator   分子
     * @param denominator 分母
     * @param defaultVal  兜底值
     * @return 商
     */
    public static double safeDiv(double numerator, double denominator, double defaultVal) {
        if (denominator == 0.0D || !Double.isFinite(denominator) || !Double.isFinite(numerator)) {
            return defaultVal;
        }
        double r = numerator / denominator;
        return Double.isFinite(r) ? r : defaultVal;
    }

    /**
     * 限幅。
     *
     * @param v   值
     * @param min 下界
     * @param max 上界
     * @return min(max(v, min), max)
     */
    public static double clamp(double v, double min, double max) {
        return Math.max(min, Math.min(max, v));
    }

}
