package com.data2ai.kafka.metrics.controller;

import com.data2ai.kafka.metrics.service.KafkaMetricsService;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.lang.management.ManagementFactory;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

@RestController
@RequestMapping("/api/v2/metrics")
public class EnhancedMetricsController {

    @Autowired
    private KafkaMetricsService kafkaMetricsService;

    private final Counter apiRequestCounter;
    private final Timer apiResponseTime;
    private final AtomicInteger kafkaClusterHealthGauge;

    public EnhancedMetricsController(KafkaMetricsService kafkaMetricsService, MeterRegistry meterRegistry) {
        this.kafkaMetricsService = kafkaMetricsService;
        this.apiRequestCounter = Counter.builder("kafka_metrics_api_requests_total")
                .description("Total number of enhanced metrics API requests")
                .register(meterRegistry);
        this.apiResponseTime = Timer.builder("kafka_metrics_api_response_time")
                .description("Response time of enhanced metrics API endpoints")
                .register(meterRegistry);
        this.kafkaClusterHealthGauge = meterRegistry.gauge("kafka_cluster_health_status", new AtomicInteger(0));
    }

    @GetMapping("/cluster/health")
    public ResponseEntity<?> getClusterHealth() {
        return apiResponseTime.record(() -> {
            apiRequestCounter.increment();
            Map<String, Object> health = kafkaMetricsService.getClusterHealth();
            boolean isHealthy = "HEALTHY".equals(health.get("status"));
            kafkaClusterHealthGauge.set(isHealthy ? 1 : 0);
            return ResponseEntity.ok(health);
        });
    }

    @GetMapping("/topics")
    public ResponseEntity<?> getTopics() {
        return apiResponseTime.record(() -> {
            apiRequestCounter.increment();
            return ResponseEntity.ok(kafkaMetricsService.getTopics());
        });
    }

    @GetMapping("/consumers")
    public ResponseEntity<?> getConsumerGroups() {
        return apiResponseTime.record(() -> {
            apiRequestCounter.increment();
            return ResponseEntity.ok(kafkaMetricsService.getConsumerGroups());
        });
    }

    @GetMapping("/performance")
    public ResponseEntity<?> getPerformanceMetrics() {
        return apiResponseTime.record(() -> {
            apiRequestCounter.increment();
            Map<String, Object> performance = new LinkedHashMap<>();
            performance.put("jvm_memory_used", Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory());
            performance.put("jvm_memory_max", Runtime.getRuntime().maxMemory());
            performance.put("active_threads", Thread.activeCount());
            performance.put("system_load", ManagementFactory.getOperatingSystemMXBean().getSystemLoadAverage());
            performance.put("timestamp", Instant.now().toString());
            return ResponseEntity.ok(performance);
        });
    }

    @PostMapping("/trace/test")
    public ResponseEntity<?> testTracing(@RequestBody Map<String, Object> payload) {
        return apiResponseTime.record(() -> {
            apiRequestCounter.increment();
            Map<String, Object> response = new LinkedHashMap<>();
            response.put("status", "success");
            response.put("trace_id", UUID.randomUUID().toString());
            response.put("span_id", UUID.randomUUID().toString().substring(0, 16));
            response.put("payload_size", payload.toString().length());
            response.put("timestamp", Instant.now().toString());
            return ResponseEntity.ok(response);
        });
    }
}
