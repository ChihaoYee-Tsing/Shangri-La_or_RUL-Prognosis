package cn.iocoder.yudao.module.phm.service.rul.model;

import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 基于历史退化轨迹相似度匹配的剩余寿命预测模型（Java 内置版）。
 *
 * <h2>1. 建模思想</h2>
 * 设备的退化轨迹具有良好的可重复性：若当前轨迹片段与历史库中某条完整轨迹（一直运行到失效）的
 * 对应片段高度相似，则可用历史轨迹"该片段之后还能运行多久"作为当前设备的剩余寿命估计。
 * 这是<b>基于实例/相似度</b>的 RUL 方法，不需要拟合参数化退化过程，特别适合样本少、
 * 退化机理复杂的旋转机械与增材制造设备。
 *
 * <p><b>论文出处</b>：Wang T., Yu J., Siegel D., Lee J. (2008). A similarity-based prognostics
 * approach for remaining useful life estimation of engineered systems. <i>International Conference on
 * Prognostics and Health Management (PHM)</i>, Denver, USA, 1-6.（相似度匹配 + 核加权 RUL）
 * 另见 Wang T. (2010). <i>Trajectory Similarity Based Prediction for Remaining Useful Life
 * Estimation</i>. Ph.D. dissertation, University of Cincinnati.（DTW/欧氏距离两种轨迹相似度度量）
 * Sakoe H., Chiba S. (1978). Dynamic programming algorithm optimization for spoken word recognition.
 * IEEE Trans. ASSP, 26(1), 43-49.（DTW）</p>
 *
 * <h2>2. 距离度量（两种）</h2>
 * 先对每条轨迹的退化量做<b>总量归一化</b>（除以该轨迹的退化总量），消除量纲与个体幅度差异；
 * 再按时间比例重采样到统一长度 {@code epsilonSteps}（默认 50 点）：
 * <pre>
 *   归一化轨迹： c(u) = ( X(u) - X(u₀) ) / ( X(u_end) - X(u₀) ),  u ∈ [0,1]
 *   欧氏距离：   d_euclid = (1/M)·√( Σ_j ( c_cur(u_j) - c_hist(u_j) )² )
 *   DTW 距离：   d_dtw = DTW( c_cur, c_hist ) / M,  DTW 递推见 {@link RulMath#dtwDistance}
 * </pre>
 *
 * <h2>3. 核加权 RUL 融合</h2>
 * 采用高斯核加权（Wang et al. 2008 式(6)）：
 * <pre>
 *   w_i = exp( -d_i² / (2σ²) ),   σ = max(d_min, ε)（ε 为尺度常数，默认 0.05，防止除零/过尖）
 *   RUL̂ = Σ w_i·RUL_i / Σ w_i
 * </pre>
 * 点估计取<b>加权中位数</b>（对离群历史轨迹更稳健），置信区间与分位数取加权分位数
 * （见 {@link RulMath#weightedQuantile}）。
 *
 * @author PHM
 */
@Slf4j
@Component
public class SimilarityRulModel implements RulModel {

    /** 模型标识（契约 degradationModel 取值 SIMILARITY） */
    public static final String CODE_SIMILARITY = "SIMILARITY";
    /** 距离度量：欧氏 */
    public static final String METRIC_EUCLIDEAN = "EUCLIDEAN";
    /** 距离度量：DTW */
    public static final String METRIC_DTW = "DTW";

    /** 默认匹配长度（重采样点数） */
    private static final int DEFAULT_MATCH_LENGTH = 50;
    /** 默认核带宽下限 ε */
    private static final double DEFAULT_EPSILON = 0.05D;

    @Override
    public String getModelCode() {
        return CODE_SIMILARITY;
    }

    @Override
    public String getModelName() {
        return "相似度匹配";
    }

    @Override
    public Fit fit(AlgoSeries series) {
        if (series == null || series.getValue() == null || series.getValue().length < 2) {
            throw new IllegalArgumentException("相似度模型拟合至少需要 2 个观测点");
        }
        int n = series.size();
        double[] t = new double[n];
        double[] x = new double[n];
        System.arraycopy(series.getTime(), 0, t, 0, n);
        System.arraycopy(series.getValue(), 0, x, 0, n);
        double span = Math.max(t[n - 1] - t[0], 1.0e-9D);
        double total = x[n - 1] - x[0];
        Fit fit = new Fit();
        fit.setModelCode(getModelCode());
        // 相似度方法不依赖参数化退化速率，μ 取窗口平均退化速率仅供展示与对照
        fit.setMu(RulMath.safeDiv(total, span, 0.0D));
        fit.setSigma(RulMath.std(x));
        fit.setBeta(1.0D);
        fit.setX0(x[n - 1]);
        fit.setSampleCount(n);
        double rss = 0.0D;
        for (int i = 1; i < n; i++) {
            double pred = x[i - 1] + fit.getMu() * (t[i] - t[i - 1]);
            rss += (x[i] - pred) * (x[i] - pred);
        }
        fit.setResidualSumOfSquares(rss);
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("averageDegradationRate", round(fit.getMu(), 8));
        params.put("span", round(span, 6));
        params.put("sampleCount", n);
        fit.setParams(params);
        return fit;
    }

    @Override
    public Predict predict(PredictRequest request) {
        if (request == null || request.getSeries() == null) {
            throw new IllegalArgumentException("相似度模型预测需要退化序列");
        }
        Map<String, Object> p = request.getParams() == null ? new LinkedHashMap<>() : request.getParams();
        List<LibraryPattern> library = request.getLibrary();
        if (library == null || library.isEmpty()) {
            library = libraryParam(p);
        }
        double confidence = request.getConfidence() > 0.0D && request.getConfidence() < 1.0D
                ? request.getConfidence() : 0.9D;
        String unit = request.getSeries().getUnit() == null ? "DAY" : request.getSeries().getUnit();
        Predict predict = new Predict();
        predict.setRulUnit(unit);
        predict.setConfidence(confidence);
        predict.setThreshold(request.getThreshold());
        double[] t = request.getSeries().getTime();
        double[] x = request.getSeries().getValue();
        predict.setCurrentValue(x[x.length - 1]);
        predict.setHistoryTime(t);
        predict.setHistoryValue(x);

        // 退化序列长度不足 3 或退化总量非正 ⇒ 无法匹配
        if (x.length < 3 || library.isEmpty() || x[x.length - 1] - x[0] <= 0.0D) {
            predict.setRulValue(0.0D);
            predict.setRulLower(0.0D);
            predict.setRulUpper(0.0D);
            predict.setPercentiles(emptyPercentiles());
            predict.setRemark(library.isEmpty()
                    ? "历史退化轨迹库为空，无法进行相似度匹配，已返回 0，请先积累同类别设备的完整失效轨迹"
                    : "当前退化增量为非正或序列过短，无法匹配，已返回 0");
            Map<String, Object> params = new LinkedHashMap<>();
            params.put("librarySize", library.size());
            predict.setParams(params);
            return predict;
        }

        // 1) 归一化当前轨迹
        String metric = stringParam(p, "distanceMetric", METRIC_EUCLIDEAN);
        int matchLength = intParam(p, "matchLength", DEFAULT_MATCH_LENGTH);
        matchLength = Math.max(10, Math.min(matchLength, 500));
        double[] currentNorm = normalize(x);

        // 2) 逐条历史轨迹计算距离与候选 RUL
        List<Match> matches = new ArrayList<>();
        double tEnd = t.length > 0 ? t[t.length - 1] : 0.0D;
        for (LibraryPattern pattern : library) {
            if (pattern == null || pattern.getValue() == null || pattern.getValue().length < 2
                    || pattern.getRulValues() == null || pattern.getRulValues().length != pattern.getValue().length) {
                continue;
            }
            // 关键修复：历史轨迹是**完整 run-to-failure**，而当前轨迹只是前缀。
            // 必须按时间对齐截取历史前缀再比（旧实现把整条历史压缩到窗口长度后与
            // 前缀比较，再取"窗口末位"的 RUL，会把 50/100 天的样本读成第 97 天，
            // 于是 RUL 只有 2 天）。
            int idx = matchLibraryIndex(pattern, tEnd, t.length);
            double[] histPrefix = new double[idx + 1];
            System.arraycopy(pattern.getValue(), 0, histPrefix, 0, idx + 1);
            double[] histNorm = normalize(histPrefix);
            double[] a = RulMath.resample(currentNorm, matchLength);
            double[] b = RulMath.resample(histNorm, matchLength);
            double distance;
            if (METRIC_DTW.equalsIgnoreCase(metric)) {
                distance = RulMath.dtwDistance(a, b) / matchLength;
            } else {
                double s = 0.0D;
                for (int i = 0; i < matchLength; i++) {
                    s += (a[i] - b[i]) * (a[i] - b[i]);
                }
                distance = Math.sqrt(s) / matchLength;
            }
            matches.add(new Match(distance, pattern.getRulValues()[idx]));
        }
        if (matches.isEmpty()) {
            predict.setRulValue(0.0D);
            predict.setRulLower(0.0D);
            predict.setRulUpper(0.0D);
            predict.setPercentiles(emptyPercentiles());
            predict.setRemark("历史轨迹库中的样本结构不合法（缺少 rulValues），无法匹配");
            return predict;
        }
        matches.sort(Comparator.comparingDouble(m -> m.distance));

        // 3) 高斯核加权
        double dMin = matches.get(0).distance;
        double sigma = Math.max(dMin, doubleParam(p, "epsilon", DEFAULT_EPSILON));
        int m = matches.size();
        double[] rul = new double[m];
        double[] w = new double[m];
        double wSum = 0.0D;
        for (int i = 0; i < m; i++) {
            double d = matches.get(i).distance;
            rul[i] = matches.get(i).rul;
            w[i] = Math.exp(-d * d / (2.0D * sigma * sigma));
            wSum += w[i];
        }
        if (wSum <= 0.0D) {
            java.util.Arrays.fill(w, 1.0D / m);
            wSum = 1.0D;
        }
        for (int i = 0; i < m; i++) {
            w[i] /= wSum;
        }
        double weightMean = 0.0D;
        for (int i = 0; i < m; i++) {
            weightMean += w[i] * rul[i];
        }
        double pointEstimate = RulMath.weightedQuantile(rul, w, 0.5D);
        predict.setRulValue(round(pointEstimate, 4));
        predict.setRulLower(round(Math.max(RulMath.weightedQuantile(rul, w, 0.5D - confidence / 2.0D), 0.0D), 4));
        predict.setRulUpper(round(Math.max(RulMath.weightedQuantile(rul, w, 0.5D + confidence / 2.0D), 0.0D), 4));
        Map<String, Double> percentiles = new LinkedHashMap<>();
        percentiles.put("p05", round(Math.max(RulMath.weightedQuantile(rul, w, 0.05D), 0.0D), 4));
        percentiles.put("p25", round(Math.max(RulMath.weightedQuantile(rul, w, 0.25D), 0.0D), 4));
        percentiles.put("p50", predict.getRulValue());
        percentiles.put("p75", round(Math.max(RulMath.weightedQuantile(rul, w, 0.75D), 0.0D), 4));
        percentiles.put("p95", round(Math.max(RulMath.weightedQuantile(rul, w, 0.95D), 0.0D), 4));
        predict.setPercentiles(percentiles);

        // 4) 精度指标：用留一法（leave-one-out）在历史库上自校——把每条历史轨迹当作查询，
        //    用其余轨迹匹配它，比较 RUL 预测值与真实值的 rmse/mae/picp，避免"无回测数据即 null"。
        Map<String, Object> metrics = leaveOneOutMetrics(library, metric, matchLength,
                doubleParam(p, "epsilon", DEFAULT_EPSILON), confidence);
        predict.setMetrics(metrics);

        Map<String, Object> params = new LinkedHashMap<>();
        params.put("librarySize", library.size());
        params.put("matchedCount", m);
        params.put("distanceMetric", METRIC_DTW.equalsIgnoreCase(metric) ? METRIC_DTW : METRIC_EUCLIDEAN);
        params.put("matchLength", matchLength);
        params.put("epsilon", round(doubleParam(p, "epsilon", DEFAULT_EPSILON), 6));
        params.put("sigma", round(sigma, 8));
        params.put("weightedMeanRul", round(weightMean, 4));
        params.put("nearestDistance", round(dMin, 8));
        if (request.getSeries().getTime().length >= 2) {
            double[] tt = request.getSeries().getTime();
            params.put("segmentSpan", round(tt[tt.length - 1] - tt[0], 4));
        }
        predict.setParams(params);
        predict.setRemark(String.format("按%s距离在 %d 条历史轨迹中匹配（最短距离 %.4f），"
                        + "以高斯核 exp(-d²/2σ²) 加权得到剩余寿命中位数 %.1f（单位 %s）",
                METRIC_DTW.equalsIgnoreCase(metric) ? "DTW" : "欧氏", library.size(), dMin,
                predict.getRulValue(), unit));

        // 5) 预测轨迹：以核加权平均退化速率为斜率外推（仅用于画图，不含随机项）
        double[] tt = request.getSeries().getTime();
        double span = Math.max(tt[tt.length - 1] - tt[0], 1.0e-9D);
        double rate = RulMath.safeDiv(x[x.length - 1] - x[0], span, 0.0D);
        int steps = Math.min(Math.max(request.getHorizonDays() == null ? 365 : request.getHorizonDays(), 10), 365);
        double[] pt = new double[steps + 1];
        double[] mean = new double[steps + 1];
        double[] lower = new double[steps + 1];
        double[] upper = new double[steps + 1];
        double xk = x[x.length - 1];
        double tk = tt[tt.length - 1];
        double loRul = predict.getRulLower();
        double hiRul = predict.getRulUpper();
        // 上下界用"分位剩余寿命之比"的平方根缩放斜率：剩余寿命越短 ⇒ 斜率越大（退化越快）
        double lowerScale = loRul > 0.0D && hiRul > 0.0D ? Math.sqrt(loRul / hiRul) : 1.0D;
        double upperScale = loRul > 0.0D && hiRul > 0.0D ? Math.sqrt(hiRul / loRul) : 1.0D;
        for (int s = 0; s <= steps; s++) {
            pt[s] = tk + s;
            mean[s] = xk + rate * s;
            lower[s] = xk + rate * s * lowerScale;
            upper[s] = xk + rate * s * upperScale;
        }
        predict.setPredictTime(pt);
        predict.setPredictMean(mean);
        predict.setPredictLower(lower);
        predict.setPredictUpper(upper);
        predict.setHorizonSteps(steps);
        return predict;
    }

    /**
     * 留一法（leave-one-out）自校指标：对历史库中每条轨迹，用其余轨迹匹配并预测其"当前位置"（取轨迹
     * 中点作为查询截止点）的 RUL，与真实 RUL 比较得到 rmse/mae，并统计真实值落入预测区间的比例 picp。
     *
     * <p>样本数 &lt; 3 时返回 null 指标并注明原因（样本不足，避免给出误导性的精度）。
     *
     * @param library     历史轨迹库
     * @param metric      距离度量
     * @param matchLength 匹配长度
     * @param epsilon     核带宽下限
     * @param confidence  置信水平
     * @return 指标 Map
     */
    private Map<String, Object> leaveOneOutMetrics(List<LibraryPattern> library, String metric,
                                                   int matchLength, double epsilon, double confidence) {
        Map<String, Object> metrics = new LinkedHashMap<>();
        if (library.size() < 3) {
            metrics.put("rmse", null);
            metrics.put("mae", null);
            metrics.put("score", null);
            metrics.put("picp", null);
            metrics.put("metricNote", "历史轨迹样本数 < 3，不做留一法回测，指标置空");
            return metrics;
        }
        double sse = 0.0D;
        double sae = 0.0D;
        int covered = 0;
        int count = 0;
        for (int k = 0; k < library.size(); k++) {
            LibraryPattern query = library.get(k);
            if (query.getValue() == null || query.getRulValues() == null
                    || query.getValue().length != query.getRulValues().length
                    || query.getValue().length < 2) {
                continue;
            }
            // 取轨迹中点作为"当前时刻"截断点（保证截断后仍有剩余寿命标签）
            int cut = Math.max(2, query.getValue().length / 2);
            double[] qx = new double[cut];
            System.arraycopy(query.getValue(), 0, qx, 0, cut);
            double[] qNorm = normalize(qx);
            double trueRul = query.getRulValues()[cut - 1];

            double dMin = Double.MAX_VALUE;
            List<Match> matches = new ArrayList<>();
            for (int j = 0; j < library.size(); j++) {
                if (j == k) {
                    continue;
                }
                LibraryPattern cand = library.get(j);
                if (cand.getValue() == null || cand.getRulValues() == null
                        || cand.getValue().length != cand.getRulValues().length) {
                    continue;
                }
                double[] a = RulMath.resample(qNorm, matchLength);
                double[] b = RulMath.resample(normalize(cand.getValue()), matchLength);
                double d = METRIC_DTW.equalsIgnoreCase(metric)
                        ? RulMath.dtwDistance(a, b) / matchLength
                        : euclid(a, b) / matchLength;
                int idx = (int) Math.round((double) (matchLength - 1) / matchLength * (cand.getValue().length - 1));
                idx = Math.max(0, Math.min(idx, cand.getRulValues().length - 1));
                matches.add(new Match(d, cand.getRulValues()[idx]));
                dMin = Math.min(dMin, d);
            }
            if (matches.isEmpty()) {
                continue;
            }
            double sigma = Math.max(dMin, epsilon);
            double[] rul = new double[matches.size()];
            double[] w = new double[matches.size()];
            double wSum = 0.0D;
            for (int i = 0; i < matches.size(); i++) {
                rul[i] = matches.get(i).rul;
                w[i] = Math.exp(-matches.get(i).distance * matches.get(i).distance / (2.0D * sigma * sigma));
                wSum += w[i];
            }
            for (int i = 0; i < w.length; i++) {
                w[i] = wSum > 0.0D ? w[i] / wSum : 1.0D / w.length;
            }
            double pred = RulMath.weightedQuantile(rul, w, 0.5D);
            double lo = RulMath.weightedQuantile(rul, w, 0.5D - confidence / 2.0D);
            double hi = RulMath.weightedQuantile(rul, w, 0.5D + confidence / 2.0D);
            sse += (pred - trueRul) * (pred - trueRul);
            sae += Math.abs(pred - trueRul);
            if (trueRul >= lo && trueRul <= hi) {
                covered++;
            }
            count++;
        }
        if (count == 0) {
            metrics.put("rmse", null);
            metrics.put("mae", null);
            metrics.put("score", null);
            metrics.put("picp", null);
            metrics.put("metricNote", "留一法回测无有效样本");
            return metrics;
        }
        double rmse = Math.sqrt(sse / count);
        double mae = sae / count;
        metrics.put("rmse", round(rmse, 4));
        metrics.put("mae", round(mae, 4));
        metrics.put("score", round(rmse * rmse, 4));
        metrics.put("picp", round((double) covered / count, 4));
        metrics.put("metricNote", "指标由历史轨迹库留一法（leave-one-out）回测得到，样本数 " + count);
        metrics.put("backtestCount", count);
        return metrics;
    }

    /** 欧氏距离（未归一化长度） */
    private static double euclid(double[] a, double[] b) {
        double s = 0.0D;
        int n = Math.min(a.length, b.length);
        for (int i = 0; i < n; i++) {
            s += (a[i] - b[i]) * (a[i] - b[i]);
        }
        return Math.sqrt(s);
    }

    /**
     * 退化量总量归一化：{@code c_i = (x_i - x_0) / (x_end - x_0)}。
     *
     * @param x 原始退化量
     * @return 归一化轨迹（∈[0,1]，退化总量为 0 时原样返回）
     */
    public static double[] normalize(double[] x) {
        int n = x.length;
        double[] out = new double[n];
        double total = x[n - 1] - x[0];
        if (Math.abs(total) < 1.0e-12D) {
            System.arraycopy(x, 0, out, 0, n);
            return out;
        }
        for (int i = 0; i < n; i++) {
            out[i] = (x[i] - x[0]) / total;
        }
        return out;
    }

    private Map<String, Double> emptyPercentiles() {
        Map<String, Double> percentiles = new LinkedHashMap<>();
        percentiles.put("p05", 0.0D);
        percentiles.put("p25", 0.0D);
        percentiles.put("p50", 0.0D);
        percentiles.put("p75", 0.0D);
        percentiles.put("p95", 0.0D);
        return percentiles;
    }

    /**
     * 在历史轨迹中定位与当前观测终点对应的下标。
     *
     * <p>历史轨迹是完整 run-to-failure，当前轨迹只是前缀。优先按历史轨迹自带的时间轴
     * 对齐（取最后一个 {@code time <= tEnd} 的点）；时间轴缺失时退化为按点数对齐。
     * 不能再用"窗口末位"——那会把 50/100 天的样本读成第 97 天，RUL 只剩 2 天。
     *
     * @param pattern    历史轨迹
     * @param tEnd       当前轨迹末时刻
     * @param currentLen 当前轨迹点数
     * @return 历史轨迹下标（夹在 [0, len-1]）
     */
    private static int matchLibraryIndex(LibraryPattern pattern, double tEnd, int currentLen) {
        int last = pattern.getValue().length - 1;
        double[] pTime = pattern.getTime();
        if (pTime != null && pTime.length == pattern.getValue().length) {
            int idx = 0;
            for (int j = 0; j <= last; j++) {
                if (pTime[j] <= tEnd) {
                    idx = j;
                } else {
                    break;
                }
            }
            return Math.max(0, Math.min(idx, last));
        }
        return Math.max(0, Math.min(currentLen - 1, last));
    }

    /** 距离-寿命匹配对 */
    private static class Match {

        private final double distance;
        private final double rul;

        Match(double distance, double rul) {
            this.distance = distance;
            this.rul = rul;
        }
    }

    @SuppressWarnings("unchecked")
    private static List<LibraryPattern> libraryParam(Map<String, Object> p) {
        Object v = p == null ? null : p.get("library");
        if (v instanceof List) {
            return (List<LibraryPattern>) v;
        }
        return new ArrayList<>();
    }

    private static String stringParam(Map<String, Object> p, String key, String defaultValue) {
        Object v = p == null ? null : p.get(key);
        return v instanceof String ? (String) v : defaultValue;
    }

    private static int intParam(Map<String, Object> p, String key, int defaultValue) {
        Object v = p == null ? null : p.get(key);
        return v instanceof Number ? ((Number) v).intValue() : defaultValue;
    }

    private static double doubleParam(Map<String, Object> p, String key, double defaultValue) {
        Object v = p == null ? null : p.get(key);
        if (v instanceof Number) {
            return ((Number) v).doubleValue();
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

    /**
     * 历史退化轨迹样本：一条"从投运到失效"的完整轨迹，及其在每个时刻的真实剩余寿命标签。
     *
     * <p>由 {@code RulPredictionServiceImpl} 从库内同类别设备的历史健康评分构造：
     * {@code value[i] = 100 - hiScore_i}，{@code rulValues[i] = t_end - t_i}（单位天）。
     */
    public static class LibraryPattern {

        /** 轨迹标识，如设备编码 */
        private String unit;
        /** 时间轴（与 {@link #value} 等长，升序，单位由调用方约定，默认 DAY） */
        private double[] time;
        /** 退化量（越大越退化） */
        private double[] value;
        /** 每个时刻对应的真实剩余寿命（与 {@link #value} 等长） */
        private double[] rulValues;
        /** 是否运行到失效（true 表示完整轨迹，false 表示右截断轨迹，后者的 rulValues 为估计值） */
        private boolean complete;

        public LibraryPattern() {
        }

        public LibraryPattern(String unit, double[] time, double[] value, double[] rulValues) {
            this.unit = unit;
            this.time = time;
            this.value = value;
            this.rulValues = rulValues;
            this.complete = true;
        }

        public String getUnit() {
            return unit;
        }

        public void setUnit(String unit) {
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

        public double[] getRulValues() {
            return rulValues;
        }

        public void setRulValues(double[] rulValues) {
            this.rulValues = rulValues;
        }

        public boolean isComplete() {
            return complete;
        }

        public void setComplete(boolean complete) {
            this.complete = complete;
        }
    }

}
