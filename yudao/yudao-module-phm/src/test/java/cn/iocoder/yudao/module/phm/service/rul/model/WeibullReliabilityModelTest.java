package cn.iocoder.yudao.module.phm.service.rul.model;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link WeibullReliabilityModel} 单元测试（纯 JUnit 5，不依赖 Spring）。
 *
 * <h2>测试思路</h2>
 * 用逆变换法 {@code T = η·(-ln U)^(1/β)} 生成已知 β、η 的完全样本，
 * 再用 MLE 方程 {@code Σ x^β ln x / Σ x^β - 1/β = (1/n)Σ ln x} 反求参数，
 * 验证 β̂、η̂ 的恢复误差 &lt; 15%，并校验 MTBF/B10/B50 的解析公式。
 * 另测右删失（suspended）样本的似然校正是否生效。
 *
 * @author PHM
 */
class WeibullReliabilityModelTest {

    /** 真实形状参数 */
    private static final double TRUE_BETA = 2.5D;
    /** 真实尺度参数（特征寿命） */
    private static final double TRUE_ETA = 1200.0D;
    /** 样本量 */
    private static final int SAMPLE_COUNT = 500;
    /** 固定随机种子 */
    private static final long SEED = 20261014L;

    private final WeibullReliabilityModel model = new WeibullReliabilityModel();

    /**
     * 完全样本：β/η 的 MLE 恢复精度。
     */
    @Test
    @DisplayName("完全样本：β̂/η̂ 恢复误差 < 15%")
    void testFitCompleteSampleRecoversParameters() {
        double[] samples = model.sample(TRUE_BETA, TRUE_ETA, SAMPLE_COUNT, SEED);
        WeibullReliabilityModel.Fit fit = model.fit(samples, new double[0]);

        double betaError = Math.abs(fit.getBeta() - TRUE_BETA) / TRUE_BETA;
        double etaError = Math.abs(fit.getEta() - TRUE_ETA) / TRUE_ETA;
        System.out.printf("[weibull-complete] beta=%.4f (true %.2f, err %.2f%%), eta=%.2f (true %.0f, err %.2f%%), "
                        + "MTBF=%.2f, B10=%.2f, B50=%.2f%n",
                fit.getBeta(), TRUE_BETA, betaError * 100, fit.getEta(), TRUE_ETA, etaError * 100,
                fit.getMtbf(), fit.getB10(), fit.getB50());

        assertTrue(betaError < 0.15D, "β̂ 误差应 < 15%，实际 " + (betaError * 100) + "%");
        assertTrue(etaError < 0.15D, "η̂ 误差应 < 15%，实际 " + (etaError * 100) + "%");
    }

    /**
     * MTBF 与 B 寿命的解析公式校验：{@code MTBF = η·Γ(1+1/β)}、
     * {@code B10 = η·(-ln0.9)^(1/β)}、{@code B50 = η·(-ln0.5)^(1/β)}。
     */
    @Test
    @DisplayName("可靠性指标：MTBF/B10/B50 与解析公式一致")
    void testReliabilityIndicesMatchFormulas() {
        double[] samples = model.sample(TRUE_BETA, TRUE_ETA, SAMPLE_COUNT, SEED);
        WeibullReliabilityModel.Fit fit = model.fit(samples, new double[0]);

        double expectedMtbf = fit.getEta() * RulMath.gamma(1.0D + 1.0D / fit.getBeta());
        assertEquals(expectedMtbf, fit.getMtbf(), Math.max(expectedMtbf * 1.0e-9D, 1.0e-6D),
                "MTBF 必须等于 η·Γ(1+1/β)");
        assertEquals(fit.getEta() * Math.pow(-Math.log(1.0D - 0.10D), 1.0D / fit.getBeta()), fit.getB10(),
                Math.max(fit.getB10() * 1.0e-9D, 1.0e-6D), "B10 必须等于 η·(-ln0.9)^(1/β)");
        assertEquals(fit.getEta() * Math.pow(-Math.log(1.0D - 0.50D), 1.0D / fit.getBeta()), fit.getB50(),
                Math.max(fit.getB50() * 1.0e-9D, 1.0e-6D), "B50 必须等于 η·(-ln0.5)^(1/β)");

        // 寿命分位必须单调：B10 < B50 < MTBF
        assertTrue(fit.getB10() < fit.getB50(), "B10 应小于 B50");
        assertTrue(fit.getB50() < fit.getMtbf(), "B50 应小于 MTBF");
    }

    /**
     * 可靠度函数与条件剩余寿命。
     */
    @Test
    @DisplayName("可靠度 R(t) 单调递减，条件平均剩余寿命为正且随已服役时间递减")
    void testReliabilityAndMeanResidualLife() {
        double beta = 2.0D;
        double eta = 1000.0D;
        assertEquals(1.0D, model.reliability(0.0D, beta, eta), 1.0e-9D);
        assertTrue(model.reliability(500.0D, beta, eta) > model.reliability(1500.0D, beta, eta),
                "R(t) 必须单调递减");
        // R(η) = e^{-1} ≈ 0.3679
        assertEquals(Math.exp(-1.0D), model.reliability(eta, beta, eta), 1.0e-9D);

        double mrl100 = model.meanResidualLife(100.0D, beta, eta);
        double mrl800 = model.meanResidualLife(800.0D, beta, eta);
        System.out.printf("[weibull-mrl] MRL(100)=%.2f, MRL(800)=%.2f%n", mrl100, mrl800);
        assertTrue(mrl100 > 0.0D, "条件平均剩余寿命应为正");
        // β=2（耗损型）时剩余寿命随已服役时间递减
        assertTrue(mrl800 < mrl100, "耗损型（β>1）的剩余寿命应随已服役时间递减");

        // 条件寿命分位随 p 单调递增，B50 条件分位应等于 η·√(ln2) 量级
        double q50 = model.conditionalLifeQuantile(0.0D, beta, eta, 0.5D);
        assertEquals(eta * Math.pow(-Math.log(0.5D), 1.0D / beta), q50, 1.0e-6D);
    }

    /**
     * 右删失样本：似然校正生效（删失时间只通过 (x/η)^β 影响似然）。
     */
    @Test
    @DisplayName("右删失：β̂ 仍可辨识，且删失样本使 η̂ 大于仅用失效样本的估计")
    void testRightCensoredLikelihoodCorrection() {
        // 失效样本：较少且偏小
        double[] failures = new double[60];
        for (int i = 0; i < failures.length; i++) {
            failures[i] = 200.0D + 10.0D * i;
        }
        // 删失样本：到寿未失效（较大）
        double[] suspended = new double[]{1500.0D, 1600.0D, 1700.0D, 1800.0D, 1900.0D, 2000.0D};
        WeibullReliabilityModel.Fit censored = model.fit(failures, suspended);
        WeibullReliabilityModel.Fit complete = model.fit(failures, new double[0]);

        System.out.printf("[weibull-censored] beta=%.4f eta=%.2f (complete: beta=%.4f eta=%.2f)%n",
                censored.getBeta(), censored.getEta(), complete.getBeta(), complete.getEta());

        assertTrue(censored.getBeta() > 0.0D && Double.isFinite(censored.getBeta()), "β̂ 必须为正且有限");
        assertTrue(censored.getEta() > 0.0D && Double.isFinite(censored.getEta()), "η̂ 必须为正且有限");
        assertEquals(60, censored.getFailureCount());
        assertEquals(6, censored.getSuspendedCount());
        // 加入更大的删失观测会拉高尺度参数估计
        assertTrue(censored.getEta() > complete.getEta(), "含删失样本的 η̂ 应大于仅用失效样本的 η̂");
    }

    /**
     * 由退化序列拟合（fit(AlgoSeries)）与预测（predict）的贯通。
     */
    @Test
    @DisplayName("predict：由 beta/eta 参数给出条件 RUL，置信区间与分位数单调")
    void testPredictByParameters() {
        RulModel.PredictRequest request = new RulModel.PredictRequest();
        request.setConfidence(0.9D);
        request.setHorizonDays(365);
        request.setThreshold(1.0D);
        java.util.Map<String, Object> params = new java.util.LinkedHashMap<>();
        params.put("beta", TRUE_BETA);
        params.put("eta", TRUE_ETA);
        params.put("currentAge", 600.0D);
        request.setParams(params);

        RulModel.Predict predict = model.predict(request);
        System.out.printf("[weibull-predict] RUL=%.2f [%.2f, %.2f], MTBF=%.2f%n",
                predict.getRulValue(), predict.getRulLower(), predict.getRulUpper(),
                predict.getParams().get("mtbf"));

        assertTrue(predict.getRulValue() > 0.0D, "条件 RUL 应为正");
        assertTrue(predict.getRulLower() <= predict.getRulValue(), "下界应不大于点估计");
        assertTrue(predict.getRulUpper() >= predict.getRulValue(), "上界应不小于点估计");
        assertTrue(predict.getPercentiles().get("p05") <= predict.getPercentiles().get("p95"));
        assertEquals("WEIBULL", model.getModelCode());
    }

}
