package cn.iocoder.yudao.module.phm.service.rul.model;

import lombok.Getter;
import lombok.Setter;

import java.util.Map;

/**
 * PHM 剩余寿命预测模型统一接口。
 *
 * <p>所有 Java 内置模型（Wiener / 粒子滤波 / Weibull / 相似度）以及未来扩展的模型都实现本接口，
 * 由 {@link RulModelRegistry} 按 {@code degradationModel} 路由。
 *
 * <p>方法命名参考 J1 的 {@code service/health/calculator/HiCalculator} 约定（{@code getXxx} + 计算方法）。
 *
 * @author PHM
 */
public interface RulModel {

    /**
     * 模型标识，取值同契约 `degradationModel` 字段：
     * WIENER | WIENER_NONLINEAR | GAMMA | IG | PF | CNN_LSTM | SIMILARITY | WEIBULL
     *
     * @return 模型标识
     */
    String getModelCode();

    /**
     * 模型中文名（用于日志与建议文案）
     *
     * @return 中文名
     */
    String getModelName();

    /**
     * 用历史退化轨迹拟合模型参数。
     *
     * @param series 退化序列（{@code t} 与 {@code x} 等长）
     * @return 拟合结果
     */
    Fit fit(AlgoSeries series);

    /**
     * 预测剩余寿命。
     *
     * @param request 预测请求（含序列、阈值、置信水平等）
     * @return 预测结果
     */
    Predict predict(PredictRequest request);

    /**
     * 退化序列（与契约 {@code AlgoSeriesDTO} 字段一致，此处用内置类型避免 service 层依赖算法服务 DTO）。
     *
     * <p>数组长度约定：{@code time}、{@code value} 必填且等长；{@code eventFlags} 可为 null。
     */
    class AlgoSeries {

        /** 时间轴（单位见 {@link #unit}），升序 */
        private double[] time;
        /** 退化量（健康指数型指标建议取 100 - hiScore，越大越退化） */
        private double[] value;
        /** 时间单位：DAY | HOUR | CYCLE */
        private String unit;
        /** 事件标记（1 表示该时刻发生失效/维修事件），可为 null */
        private int[] eventFlags;

        public AlgoSeries() {
        }

        public AlgoSeries(double[] time, double[] value) {
            this.time = time;
            this.value = value;
            this.unit = "DAY";
        }

        public AlgoSeries(double[] time, double[] value, String unit) {
            this.time = time;
            this.value = value;
            this.unit = unit;
        }

        public double[] getTime() {
            return time;
        }

        public void setTime(double[] time) {
            this.time = time;
        }

        public double[] getValue() {
            return value;
        }

        public void setValue(double[] value) {
            this.value = value;
        }

        public String getUnit() {
            return unit;
        }

        public void setUnit(String unit) {
            this.unit = unit;
        }

        public int[] getEventFlags() {
            return eventFlags;
        }

        public void setEventFlags(int[] eventFlags) {
            this.eventFlags = eventFlags;
        }

        /**
         * 序列长度校验（可用于快速失败）
         *
         * @return 有效观测点数
         */
        public int size() {
            if (time == null || value == null) {
                return 0;
            }
            return Math.min(time.length, value.length);
        }
    }

    /**
     * 预测请求。
     */
    class PredictRequest {

        /** 退化序列 */
        private AlgoSeries series;
        /** 失效阈值 w（退化量与 series.value 同量纲；健康指数型建议为 100 - 60 = 40） */
        private double threshold;
        /** 置信水平，如 0.9 */
        private double confidence = 0.9D;
        /** 预测视界（天），用于曲线长度与预警分级 */
        private Integer horizonDays = 365;
        /** 模型类型标识（由 Registry 填充，便于模型内部区分调用来源） */
        private String degradationModel;
        /** 扩展参数（如相似度模型的历史轨迹库、粒子数、距离度量等） */
        private Map<String, Object> params;

        /** 历史退化轨迹库（{@link SimilarityRulModel} 专用） */
        private java.util.List<SimilarityRulModel.LibraryPattern> library;

        public PredictRequest() {
        }

        public PredictRequest(AlgoSeries series, double threshold) {
            this.series = series;
            this.threshold = threshold;
        }

        public AlgoSeries getSeries() {
            return series;
        }

        public void setSeries(AlgoSeries series) {
            this.series = series;
        }

        public double getThreshold() {
            return threshold;
        }

        public void setThreshold(double threshold) {
            this.threshold = threshold;
        }

        public double getConfidence() {
            return confidence;
        }

        public void setConfidence(double confidence) {
            this.confidence = confidence;
        }

        public Integer getHorizonDays() {
            return horizonDays;
        }

        public void setHorizonDays(Integer horizonDays) {
            this.horizonDays = horizonDays;
        }

        public String getDegradationModel() {
            return degradationModel;
        }

        public void setDegradationModel(String degradationModel) {
            this.degradationModel = degradationModel;
        }

        public Map<String, Object> getParams() {
            return params;
        }

        public void setParams(Map<String, Object> params) {
            this.params = params;
        }

        public java.util.List<SimilarityRulModel.LibraryPattern> getLibrary() {
            return library;
        }

        public void setLibrary(java.util.List<SimilarityRulModel.LibraryPattern> library) {
            this.library = library;
        }
    }

    /**
     * 拟合结果。
     */
    @Getter
    @Setter
    class Fit {

        /** 模型标识 */
        private String modelCode;
        /** 退化过程漂移参数 μ */
        private double mu;
        /** 扩散参数 σ */
        private double sigma;
        /** 非线性时间尺度参数 β（线性模型固定为 1） */
        private double beta = 1.0D;
        /** 当前退化量 x0（拟合窗口最后一个观测） */
        private double x0;
        /** 加权残差平方和（用于回测） */
        private double residualSumOfSquares;
        /** 观测点数 */
        private int sampleCount;
        /** 负对数似然值（越小拟合越好） */
        private double negativeLogLikelihood;
        /** 模型参数快照（写入 {@code phm_rul_prediction.params_json}） */
        private Map<String, Object> params;
        // ---- 威布尔/可靠性模型专用字段（供 WeibullReliabilityModel 写回）----
        /** 威布尔尺度参数 η */
        private double eta;
        /** 平均无故障时间 */
        private double mtbf;
        /** 10% 失效寿命 */
        private double b10;
        /** 50% 失效寿命 */
        private double b50;
        /** 失效样本数 */
        private int failureCount;
        /** 右删失（未失效）样本数 */
        private int suspendedCount;
        /** 平均寿命 */
        private double meanLife;
        /** 对数似然值 */
        private double logLikelihood;


        public String getModelCode() {
            return modelCode;
        }

        public void setModelCode(String modelCode) {
            this.modelCode = modelCode;
        }

        public double getMu() {
            return mu;
        }

        public void setMu(double mu) {
            this.mu = mu;
        }

        public double getSigma() {
            return sigma;
        }

        public void setSigma(double sigma) {
            this.sigma = sigma;
        }

        public double getBeta() {
            return beta;
        }

        public void setBeta(double beta) {
            this.beta = beta;
        }

        public double getX0() {
            return x0;
        }

        public void setX0(double x0) {
            this.x0 = x0;
        }

        public double getResidualSumOfSquares() {
            return residualSumOfSquares;
        }

        public void setResidualSumOfSquares(double residualSumOfSquares) {
            this.residualSumOfSquares = residualSumOfSquares;
        }

        public int getSampleCount() {
            return sampleCount;
        }

        public void setSampleCount(int sampleCount) {
            this.sampleCount = sampleCount;
        }

        public double getNegativeLogLikelihood() {
            return negativeLogLikelihood;
        }

        public void setNegativeLogLikelihood(double negativeLogLikelihood) {
            this.negativeLogLikelihood = negativeLogLikelihood;
        }

        public Map<String, Object> getParams() {
            return params;
        }

        public void setParams(Map<String, Object> params) {
            this.params = params;
        }
    }

    /**
     * 预测结果。
     */
    class Predict {

        /** RUL 点估计（与 {@link #rulUnit} 同单位） */
        private double rulValue;
        /** 单位：DAY | HOUR | CYCLE */
        private String rulUnit = "DAY";
        /** 置信下界 */
        private double rulLower;
        /** 置信上界 */
        private double rulUpper;
        /** 实际使用的置信水平 */
        private double confidence = 0.9D;
        /** 当前退化量 */
        private double currentValue;
        /** 失效阈值 */
        private double threshold;
        /** 模型参数快照 */
        private Map<String, Object> params;
        /** 精度指标快照（rmse/mae/score/picp，无回测数据时为 null） */
        private Map<String, Object> metrics;
        /** 分位数：p05/p25/p50/p75/p95 */
        private Map<String, Double> percentiles;
        /** 预测曲线的外推步数（从当前时刻向后） */
        private int horizonSteps;
        /** 预测曲线（时间轴，绝对刻度，接在 historyTime 之后） */
        private double[] predictTime;
        /** 预测均值轨迹 */
        private double[] predictMean;
        /** 预测下界轨迹（同置信水平的分位轨迹） */
        private double[] predictLower;
        /** 预测上界轨迹 */
        private double[] predictUpper;
        /** 历史时间轴 */
        private double[] historyTime;
        /** 历史退化量 */
        private double[] historyValue;
        /** 补充说明（中文，进入 suggestion 前缀） */
        private String remark;

        public double getRulValue() {
            return rulValue;
        }

        public void setRulValue(double rulValue) {
            this.rulValue = rulValue;
        }

        public String getRulUnit() {
            return rulUnit;
        }

        public void setRulUnit(String rulUnit) {
            this.rulUnit = rulUnit;
        }

        public double getRulLower() {
            return rulLower;
        }

        public void setRulLower(double rulLower) {
            this.rulLower = rulLower;
        }

        public double getRulUpper() {
            return rulUpper;
        }

        public void setRulUpper(double rulUpper) {
            this.rulUpper = rulUpper;
        }

        public double getConfidence() {
            return confidence;
        }

        public void setConfidence(double confidence) {
            this.confidence = confidence;
        }

        public double getCurrentValue() {
            return currentValue;
        }

        public void setCurrentValue(double currentValue) {
            this.currentValue = currentValue;
        }

        public double getThreshold() {
            return threshold;
        }

        public void setThreshold(double threshold) {
            this.threshold = threshold;
        }

        public Map<String, Object> getParams() {
            return params;
        }

        public void setParams(Map<String, Object> params) {
            this.params = params;
        }

        public Map<String, Object> getMetrics() {
            return metrics;
        }

        public void setMetrics(Map<String, Object> metrics) {
            this.metrics = metrics;
        }

        public Map<String, Double> getPercentiles() {
            return percentiles;
        }

        public void setPercentiles(Map<String, Double> percentiles) {
            this.percentiles = percentiles;
        }

        public int getHorizonSteps() {
            return horizonSteps;
        }

        public void setHorizonSteps(int horizonSteps) {
            this.horizonSteps = horizonSteps;
        }

        public double[] getPredictTime() {
            return predictTime;
        }

        public void setPredictTime(double[] predictTime) {
            this.predictTime = predictTime;
        }

        public double[] getPredictMean() {
            return predictMean;
        }

        public void setPredictMean(double[] predictMean) {
            this.predictMean = predictMean;
        }

        public double[] getPredictLower() {
            return predictLower;
        }

        public void setPredictLower(double[] predictLower) {
            this.predictLower = predictLower;
        }

        public double[] getPredictUpper() {
            return predictUpper;
        }

        public void setPredictUpper(double[] predictUpper) {
            this.predictUpper = predictUpper;
        }

        public double[] getHistoryTime() {
            return historyTime;
        }

        public void setHistoryTime(double[] historyTime) {
            this.historyTime = historyTime;
        }

        public double[] getHistoryValue() {
            return historyValue;
        }

        public void setHistoryValue(double[] historyValue) {
            this.historyValue = historyValue;
        }

        public String getRemark() {
            return remark;
        }

        public void setRemark(String remark) {
            this.remark = remark;
        }
    }

}
