package cn.iocoder.yudao.module.phm.service.rul.model;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Random;

import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link ParticleFilterModel} 单元测试（纯 JUnit 5，不依赖 Spring）。
 *
 * <h2>测试思路</h2>
 * 在线性退化 {@code x_k = x_{k-1} + μΔt + σ√Δt·ε} 下，解析解为
 * {@code E[RUL] = (w - x_k)/μ}（同 {@link WienerProcessModel} 的逆高斯首达时间均值）。
 * 用 200 个完全观测的日尺度序列驱动粒子滤波，比较 PF 的 RUL 中位数与解析解，
 * 要求相对误差 &lt; 20%（粒子数 2000，速率随机游走噪声 σ_μ = 0，使状态模型与该解析解一致）。
 *
 * <p>注意：PF 的中位数与均值在 RUL 分布右偏时天然存在小差异，故阈值取 20% 而非 10%。
 *
 * @author PHM
 */
class ParticleFilterModelTest {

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
    /** 固定随机种子 */
    private static final long SEED = 20261014L;

    /**
     * 核心断言：PF 的 RUL 中位数与解析解 {@code (w-x_k)/μ} 的相对误差 &lt; 20%。
     */
    @Test
    @DisplayName("线性退化：粒子滤波 RUL 与解析解 (w-x)/μ 误差 < 20%")
    void testParticleFilterMatchesAnalyticRul() {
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
            xPrev = xPrev + TRUE_MU; // 已知漂移，独立验证未来首达分布
            x[i] = xPrev;
        }
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(t, x);

        ParticleFilterModel model = new ParticleFilterModel(2000);
        RulModel.PredictRequest request = new RulModel.PredictRequest(series, THRESHOLD);
        request.setConfidence(0.9D);
        request.setHorizonDays(365);
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("particleCount", 2000);
        params.put("sigma", TRUE_SIGMA);
        params.put("sigmaMu", 0.0D);
        params.put("sigmaObs", 1e-6D);
        params.put("driftInitSigma", 0.0D);
        params.put("seed", (double) SEED);
        request.setParams(params);

        RulModel.Predict predict = model.predict(request);

        // 解析解：以"滤波后观测到的最后一个退化量"为初值
        double xk = x[N - 1];
        double distance=THRESHOLD-xk;
        double analytic=RulMath.invGaussQuantile(.5,distance/TRUE_MU,distance*distance/(TRUE_SIGMA*TRUE_SIGMA));
        // PF 返回中位数，解析解是均值；线性 Wiener 的 FHT 右偏，中位数略小于均值，故比较量级
        double error = Math.abs(predict.getRulValue() - analytic) / analytic;
        System.out.printf("[pf] x_k=%.4f, analytic RUL=%.2f, PF median=%.2f, error=%.2f%%, "
                        + "[lower,upper]=[%.2f,%.2f]%n",
                xk, analytic, predict.getRulValue(), error * 100,
                predict.getRulLower(), predict.getRulUpper());

        assertTrue(error < 0.10D,
                String.format("PF RUL 与解析解中位数误差应 < 10%%（抽样容差），实际 %.2f%%（PF=%.2f，解析=%.2f）",
                        error * 100, predict.getRulValue(), analytic));
        assertTrue(predict.getRulLower() < predict.getRulValue(), "置信下界应小于中位数");
        assertTrue(predict.getRulUpper() > predict.getRulValue(), "置信上界应大于中位数");
        assertTrue(predict.getPercentiles().get("p05") <= predict.getPercentiles().get("p50"));
        assertTrue(predict.getPercentiles().get("p50") <= predict.getPercentiles().get("p95"));
    }

    /**
     * 拟合结果自检：μ̂、σ̂ 与真实值同量级；RUL 随阈值单调递增。
     */
    @Test
    @DisplayName("PF 拟合与单调性：μ̂ 接近真值，阈值越大 RUL 越大")
    void testFitAndMonotonicity() {
        double[] t = new double[N];
        double[] x = new double[N];
        Random rnd = new Random(SEED + 9);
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
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(t, x);
        ParticleFilterModel model = new ParticleFilterModel(1000);
        RulModel.Fit fit = model.fit(series);

        double muError = Math.abs(fit.getMu() - TRUE_MU) / TRUE_MU;
        System.out.printf("[pf-fit] mu=%.6f (true %.6f, err %.2f%%), sigma=%.6f%n",
                fit.getMu(), TRUE_MU, muError * 100, fit.getSigma());
        assertTrue(muError < 0.20D, "PF 拟合的 μ̂ 误差应 < 20%，实际 " + (muError * 100) + "%");
        assertTrue(fit.getSigma() > 0.0D, "σ̂ 应为正");

        RulModel.Predict low = predictWithThreshold(model, series, 0.8D);
        RulModel.Predict high = predictWithThreshold(model, series, 1.2D);
        assertTrue(high.getRulValue() > low.getRulValue(), "阈值越大，剩余寿命应越长");
    }

    /**
     * 以指定阈值预测（复用同一套粒子参数）
     */
    private RulModel.Predict predictWithThreshold(ParticleFilterModel model, RulModel.AlgoSeries series,
                                                  double threshold) {
        RulModel.PredictRequest request = new RulModel.PredictRequest(series, threshold);
        request.setConfidence(0.9D);
        request.setHorizonDays(365);
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("particleCount", 1000);
        params.put("sigma", TRUE_SIGMA);
        params.put("sigmaMu", 0.0D);
        params.put("sigmaObs", TRUE_SIGMA);
        params.put("seed", (double) SEED);
        request.setParams(params);
        return model.predict(request);
    }

    /**
     * 相似度模型（同包内一并自检）：用已知线性退化轨迹库匹配查询片段，RUL 误差应可控。
     */
    @Test
    @DisplayName("相似度模型：欧氏距离与 DTW 两种度量都能给出合理 RUL")
    void testSimilarityModelWithLibrary() {
        // 构造历史轨迹库：50 条相同退化速率的完整轨迹（生命周期 100 天），带不同噪声
        int librarySize = 50;
        int life = 100;
        java.util.List<SimilarityRulModel.LibraryPattern> library = new java.util.ArrayList<>();
        for (int u = 0; u < librarySize; u++) {
            Random rnd = new Random(SEED + 100 + u);
            double[] tt = new double[life];
            double[] vv = new double[life];
            double[] rr = new double[life];
            double v = 0.0D;
            for (int i = 0; i < life; i++) {
                tt[i] = i;
                v = v + 0.01D + 0.001D * rnd.nextGaussian();
                vv[i] = v;
                rr[i] = life - 1 - i;   // 该时刻的真实剩余寿命（天）
            }
            library.add(new SimilarityRulModel.LibraryPattern("unit-" + u, tt, vv, rr));
        }
        // 当前轨迹：前 50 天（真实剩余寿命 50 天）
        double[] ct = new double[50];
        double[] cv = new double[50];
        Random rnd = new Random(SEED + 999);
        double v = 0.0D;
        for (int i = 0; i < 50; i++) {
            ct[i] = i;
            v = v + 0.01D + 0.001D * rnd.nextGaussian();
            cv[i] = v;
        }
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(ct, cv);

        SimilarityRulModel model = new SimilarityRulModel();
        for (String metric : new String[]{"EUCLIDEAN", "DTW"}) {
            RulModel.PredictRequest request = new RulModel.PredictRequest(series, 1.0D);
            request.setConfidence(0.9D);
            request.setHorizonDays(60);
            request.setLibrary(library);
            Map<String, Object> params = new LinkedHashMap<>();
            params.put("distanceMetric", metric);
            params.put("matchLength", 50);
            request.setParams(params);

            RulModel.Predict predict = model.predict(request);
            System.out.printf("[similarity-%s] RUL=%.2f [%.2f,%.2f], metrics=%s%n",
                    metric, predict.getRulValue(), predict.getRulLower(), predict.getRulUpper(),
                    predict.getMetrics());
            assertTrue(predict.getRulValue() > 30.0D && predict.getRulValue() < 70.0D,
                    metric + " 度量的 RUL 应落在 [30,70]，实际 " + predict.getRulValue());
            assertTrue(predict.getMetrics() != null && predict.getMetrics().get("rmse") != null,
                    "留一法回测应给出 rmse 指标");
        }
    }

}
