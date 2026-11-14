package cn.iocoder.yudao.module.phm.service.rul.model;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Wiener 在低频、噪声、非严格单调退化上的稳健性回归测试.
 *
 * <p>对应 repro 图暴露的缺陷：锯齿/噪声把 MLE 漂移估成 0/负数后，旧逻辑直接
 * 返回 RUL=0；本测试锁定"正趋势必须给出正 RUL、无趋势必须封顶而不是 0"。</p>
 */
class WienerRobustTest {

    private static final double THRESHOLD = 40.0D;

    private static RulModel.Predict predict(WienerProcessModel model, double[] t, double[] x,
                                            int horizonDays) {
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(t, x);
        RulModel.PredictRequest req = new RulModel.PredictRequest(series, THRESHOLD);
        req.setConfidence(0.9D);
        req.setHorizonDays(horizonDays);
        return model.predict(req);
    }

    @Test
    @DisplayName("锯齿噪声 + 正趋势：μ>0 且 RUL 为正、有限（不得返回 0）")
    void noisyPositiveTrendMustNotReturnZero() {
        int n = 20;                       // 对应 repro 的挤出早期 cut
        double[] t = new double[n];
        double[] x = new double[n];
        for (int i = 0; i < n; i++) {
            t[i] = 5.0D * i;
            // 潜在趋势 40*t/174，叠加 ±9 的周期抖动
            x[i] = 40.0D * t[i] / 174.0D + 9.0D * Math.sin(2.0D * Math.PI * t[i] / 9.0D);
        }
        WienerProcessModel model = WienerProcessModel.linear();
        RulModel.Fit fit = model.fit(new RulModel.AlgoSeries(t, x));
        RulModel.Predict p = predict(model, t, x, 365);
        System.out.printf("[robust-sawtooth] mu=%.6f x0=%.3f rul=%.2f [%.2f,%.2f]%n",
                fit.getMu(), fit.getX0(), p.getRulValue(), p.getRulLower(), p.getRulUpper());
        assertTrue(fit.getMu() > 0.0D, "正趋势下 μ 必须为正，实际 " + fit.getMu());
        assertTrue(p.getRulValue() > 0.0D, "正趋势下不得返回 RUL=0");
        assertTrue(p.getRulValue() < 5000.0D, "RUL 不应发散");
    }

    @Test
    @DisplayName("无正趋势：拒绝不可辨识的RUL，禁止伪造封顶寿命")
    void flatSeriesMustBeUnavailable() {
        int n = 30;
        double[] t = new double[n];
        double[] x = new double[n];
        for (int i = 0; i < n; i++) {
            t[i] = i;
            x[i] = 5.0D + ((i % 2 == 0) ? 0.2D : -0.2D); // 交替噪声，OLS 斜率=0
        }
        WienerProcessModel model = WienerProcessModel.linear();
        RulModel.Fit fit = model.fit(new RulModel.AlgoSeries(t, x));
        assertTrue(fit.getMu() <= 0.0D);
        org.junit.jupiter.api.Assertions.assertThrows(IllegalArgumentException.class, () -> predict(model,t,x,365));

    }
}
