package cn.iocoder.yudao.module.phm.service.health;

import java.util.List;
import java.util.Set;

/** The Phase 1 adapters send these keys separately from their operating context. */
public final class DeviceMetricPolicy {

    private static final List<String> PERFORMANCE = List.of(
            "nozzle1_temp_error_c", "shaker_amp_error_mm", "cnc_spindle_speed_error_rpm");
    private static final Set<String> CONTEXT = Set.of(
            "nozzle1_temp_c", "nozzle1_target_c",
            "shaker_freq_hz", "shaker_amp_mm", "shaker_current_a",
            "cnc_spindle_rate_raw", "cnc_feed_override_raw", "cnc_spindle_override_raw");

    private DeviceMetricPolicy() {
    }

    public static boolean isPerformanceCandidate(String key) {
        return key != null && !CONTEXT.contains(key);
    }

    public static String preferredMetric(Set<String> keys) {
        return PERFORMANCE.stream().filter(keys::contains).findFirst().orElse(null);
    }
}
