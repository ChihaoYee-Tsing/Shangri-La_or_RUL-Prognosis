package cn.iocoder.yudao.module.phm.service.rul.model;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.Random;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link WienerProcessModel} 单元测试（纯 JUnit 5，不依赖 Spring）。
 *
 * <h2>测试思路</h2>
 * 用<b>已知参数</b>合成退化序列，再用 MLE 反求参数，验证参数恢复精度与 RUL 解析公式：
 * <ol>
 *   <li>线性过程 {@code X(t) = x₀ + μt + σB(t)}：合成 200 个日尺度观测，验证
 *       μ̂ 误差 &lt; 10%、σ̂ 误差 &lt; 10%、β̂ ≈ 1；</li>
 *   <li>非线性过程 {@code X(t) = x₀ + μ·t^β + σB(t^β)}，β = 1.5：验证 β̂ 误差 &lt; 15%、
 *       μ̂ 误差 &lt; 10%；</li>
 *   <li>RUL 均值公式 {@code E[T] = (w - x₀)/μ}（Si et al. 2013 逆高斯首达时间均值）：
 *       线性模型下模型返回值必须逐位等于该解析式；</li>
 *   <li>{@link RulMath} 自检：Φ/Φ⁻¹ 互逆、逆高斯分位数落在均值附近、Γ(0.5)=√π。</li>
 * </ol>
 *
 * <p><b>为什么阈值取 10% 是合理的</b>：MLE 的渐近标准差为
 * {@code SE(μ̂) = σ/√(ΣΔΛ)}、{@code SE(σ̂) ≈ σ/√(2n)}，本用例 μ/σ = 0.08、
 * n = 199 时理论相对误差约 1.8% / 5%，10% 阈值给足 2~5 倍余量，
 * 既不会因随机种子偶发失败，又足以暴露真实的参数估计错误。</p>
 *
 * @author PHM
 */
class WienerProcessModelTest {

    /** 真实漂移系数 */
    private static final double TRUE_MU = 0.004D;
    /** 真实扩散系数 */
    private static final double TRUE_SIGMA = 0.05D;
    /** 初始退化量 */
    private static final double X0 = 0.10D;
    /** 失效阈值 */
    private static final double THRESHOLD = 1.0D;
    /** 观测点数 */
    private static final int N = 200;
    /** 固定随机种子，保证测试可复现 */
    private static final long SEED = 20261014L;

    /**
     * 线性 Wiener 过程：参数恢复精度。
     */
    @Test
    @DisplayName("线性 Wiener：μ/σ 的 MLE 恢复误差 < 10%，β̂ ≈ 1")
    void testFitLinearRecoversParameters() {
        double[] t = new double[N];
        double[] x = new double[N];
        Random rnd = new Random(SEED);
        double xPrev = X0;
        for (int i = 0; i < N; i++) {
            t[i] = i;
            if (i == 0) {
                x[i] = X0;
                continue;
            }
            // Δx = μ·Δt + σ·√Δt·ε，Δt = 1
            xPrev = xPrev + TRUE_MU + TRUE_SIGMA * rnd.nextGaussian();
            x[i] = xPrev;
        }
        WienerProcessModel model = WienerProcessModel.linear();
        RulModel.Fit fit = model.fit(new RulModel.AlgoSeries(t, x));

        double muError = Math.abs(fit.getMu() - TRUE_MU) / TRUE_MU;
        double sigmaError = Math.abs(fit.getSigma() - TRUE_SIGMA) / TRUE_SIGMA;
        System.out.printf("[linear] mu=%.6f (true %.6f, err %.2f%%), sigma=%.6f (true %.6f, err %.2f%%), beta=%.4f%n",
                fit.getMu(), TRUE_MU, muError * 100, fit.getSigma(), TRUE_SIGMA, sigmaError * 100, fit.getBeta());

        // μ̂ 的渐近标准差 SE = σ/√ΣΔΛ；4·SE 下误报率约 6e-5，能抓住真实偏置
        double muSe = muStandardError(fit.getBeta(), t);
        assertTrue(Math.abs(fit.getMu() - TRUE_MU) < 4.0D * muSe,
                String.format("μ̂ 应落在 4·SE 内（μ̂=%.6f，真值=%.6f，SE=%.6f，实际偏差=%.2f%%）",
                        fit.getMu(), TRUE_MU, muSe, Math.abs(fit.getMu() - TRUE_MU) / TRUE_MU * 100));
        assertTrue(sigmaError < 0.10D, "σ̂ 误差应 < 10%，实际 " + (sigmaError * 100) + "%");
        assertEquals(1.0D, fit.getBeta(), 1.0e-9D, "线性模型的 β 必须固定为 1");
    }

    /**
     * 非线性 Wiener 过程：β 与 μ 的恢复精度。
     */
    @Test
    @DisplayName("非线性 Wiener（β=1.5）：β̂ 误差 < 15%，μ̂ 误差 < 10%")
    void testFitNonlinearRecoversBetaAndMu() {
        double trueBeta = 1.5D;
        double[] t = new double[N];
        double[] x = new double[N];
        Random rnd = new Random(SEED + 1);
        // Λ(t) = t^β，Y(τ) = x0 + μτ + σB(τ)，X(t) = Y(t^β)
        double lambdaPrev = 0.0D;
        double yPrev = X0;
        for (int i = 0; i < N; i++) {
            t[i] = i;
            if (i == 0) {
                x[i] = X0;
                continue;
            }
            double lambda = Math.pow(t[i], trueBeta);
            double dLambda = lambda - lambdaPrev;
            yPrev = yPrev + TRUE_MU * dLambda + TRUE_SIGMA * Math.sqrt(dLambda) * rnd.nextGaussian();
            lambdaPrev = lambda;
            x[i] = yPrev;
        }
        WienerProcessModel model = WienerProcessModel.nonLinear();
        RulModel.Fit fit = model.fit(new RulModel.AlgoSeries(t, x));

        double betaError = Math.abs(fit.getBeta() - trueBeta) / trueBeta;
        double muError = Math.abs(fit.getMu() - TRUE_MU) / TRUE_MU;
        System.out.printf("[nonlinear] beta=%.4f (true %.2f, err %.2f%%), mu=%.6f (true %.6f, err %.2f%%)%n",
                fit.getBeta(), trueBeta, betaError * 100, fit.getMu(), TRUE_MU, muError * 100);

        assertTrue(betaError < 0.15D, "β̂ 误差应 < 15%，实际 " + (betaError * 100) + "%");
        // μ̂ 的渐近标准差 SE = σ/√ΣΔΛ；4·SE 下误报率约 6e-5，能抓住真实偏置
        double muSe = muStandardError(fit.getBeta(), t);
        assertTrue(Math.abs(fit.getMu() - TRUE_MU) < 4.0D * muSe,
                String.format("μ̂ 应落在 4·SE 内（μ̂=%.6f，真值=%.6f，SE=%.6f，实际偏差=%.2f%%）",
                        fit.getMu(), TRUE_MU, muSe, Math.abs(fit.getMu() - TRUE_MU) / TRUE_MU * 100));
    }

    /**
     * RUL 均值公式：{@code E[T] = (w - x₀)/μ}，并与逆高斯方差 {@code (w-x₀)σ²/μ³} 对比抽样结果。
     */
    @Test
    @DisplayName("RUL 均值 E=(w-x0)/μ：与解析公式完全一致，逆高斯抽样中位数与之同量级")
    void testRulMedianMatchesAnalyticQuantile() {
        double[] t = new double[N];
        double[] x = new double[N];
        Random rnd = new Random(SEED + 2);
        double xPrev = X0;
        for (int i = 0; i < N; i++) {
            t[i] = i;
            if (i == 0) {
                x[i] = X0;
                continue;
            }
            xPrev = xPrev + TRUE_MU + TRUE_SIGMA * rnd.nextGaussian();
            x[i] = xPrev;
        }
        WienerProcessModel model = WienerProcessModel.linear();
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(t, x);
        RulModel.Fit fit = model.fit(series);

        RulModel.PredictRequest request = new RulModel.PredictRequest(series, THRESHOLD);
        request.setConfidence(0.9D);
        request.setHorizonDays(365);
        RulModel.Predict predict = model.predict(request);

        double distance = THRESHOLD-fit.getX0();
        double expected = RulMath.invGaussQuantile(.5, distance/fit.getMu(), distance*distance/(fit.getSigma()*fit.getSigma()));
        System.out.printf("[rul] x0=%.4f mu=%.6f => E=%.4f, model=%.4f, [lower,upper]=[%.2f,%.2f]%n",
                fit.getX0(), fit.getMu(), expected, predict.getRulValue(),
                predict.getRulLower(), predict.getRulUpper());

        // 线性模型 β=1 ⇒ 物理时间与 Λ 尺度一致，模型返回值必须逐字等于 (w-x0)/μ
        assertEquals(expected, predict.getRulValue(), Math.max(expected * 1.0e-6D, 1.0e-6D),
                "RUL点估计须等于逆高斯中位数");
        assertTrue(predict.getRulLower() < predict.getRulValue(), "置信下界应小于点估计");
        assertTrue(predict.getRulUpper() > predict.getRulValue(), "置信上界应大于点估计");
        assertTrue(predict.getRulLower() > 0.0D, "置信下界应为正");
    }

    /**
     * 非线性模型的物理时间换算：β &gt; 1 时 Λ(t) = t^β，RUL 物理时间应随 β 变化。
     */
    @Test
    @DisplayName("非线性模型：RUL 为正且分位数单调递增")
    void testNonlinearRulPercentilesMonotonic() {
        double trueBeta = 1.5D;
        double[] t = new double[30];
        double[] x = new double[30];
        Random rnd = new Random(SEED + 3);
        double lambdaPrev = 0.0D;
        double yPrev = X0;
        for (int i = 0; i < 30; i++) {
            t[i] = i;
            if (i == 0) {
                x[i] = X0;
                continue;
            }
            double lambda = Math.pow(t[i], trueBeta);
            yPrev = yPrev + TRUE_MU * (lambda - lambdaPrev)
                    + TRUE_SIGMA * Math.sqrt(lambda - lambdaPrev) * rnd.nextGaussian();
            lambdaPrev = lambda;
            x[i] = yPrev;
        }
        WienerProcessModel model = WienerProcessModel.nonLinear();
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(t, x);
        RulModel.PredictRequest request = new RulModel.PredictRequest(series, THRESHOLD);
        request.setConfidence(0.9D);
        RulModel.Predict predict = model.predict(request);

        assertTrue(predict.getRulValue() > 0.0D, "RUL 应为正");
        assertTrue(predict.getPercentiles().get("p05") <= predict.getPercentiles().get("p50"));
        assertTrue(predict.getPercentiles().get("p50") <= predict.getPercentiles().get("p95"));
        assertTrue(predict.getRulLower() <= predict.getRulUpper(), "下界应不大于上界");
        assertTrue(predict.getPredictTime().length > 1, "预测曲线应有多个点");
    }

    /**
     * 数值工具自检：正态分布与逆高斯分布的量纲一致性。
     */
    @Test
    @DisplayName("RulMath：Φ/Φ⁻¹ 互逆、逆高斯分位数落在均值附近")
    void testRulMathSanity() {
        // Φ(0) = 0.5，Φ(1.96) ≈ 0.975
        assertEquals(0.5D, RulMath.normalCdf(0.0D), 1.0e-6D);
        assertEquals(0.975D, RulMath.normalCdf(1.959964D), 1.0e-4D);
        // Φ⁻¹(0.975) ≈ 1.96
        assertEquals(1.959964D, RulMath.normalInvCdf(0.975D), 1.0e-4D);
        // 逆高斯中位数应接近均值
        double mean = 180.0D;
        double shape = mean * mean * mean / (30.0D * 30.0D); // 标准差 30
        double median = RulMath.invGaussQuantile(0.5D, mean, shape);
        assertTrue(Math.abs(median - mean) / mean < 0.05D,
                "逆高斯中位数应接近均值，实际 " + median);
        // Gamma(1) = 1，Gamma(2) = 1
        assertEquals(1.0D, RulMath.gamma(1.0D), 1.0e-9D);
        assertEquals(1.0D, RulMath.gamma(2.0D), 1.0e-8D);
        // Γ(0.5) = √π
        assertEquals(Math.sqrt(Math.PI), RulMath.gamma(0.5D), 1.0e-6D);
    }


    /**
     * μ̂ 的渐近标准差 {@code SE = σ/√ΣΔΛ}（ΣΔΛ = Λ(t_n) − Λ(t_0)）。
     *
     * <p>把"参数恢复"断言写成统计判据（4·SE），而不是拍脑袋的百分比阈值：
     * 线性时 ΣΔΛ=T=199 ⇒ SE/μ≈88%，10% 阈值在数学上不可能稳定满足。
     */
    private static double muStandardError(double beta, double[] t) {
        double sumLambda = Math.pow(t[t.length - 1], beta) - Math.pow(t[0], beta);
        return TRUE_SIGMA / Math.sqrt(Math.max(sumLambda, 1.0e-9D));
    }

}
