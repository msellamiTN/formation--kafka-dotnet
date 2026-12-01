package com.data2ai.kafka.metrics.config;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import jakarta.annotation.PostConstruct;
import java.util.concurrent.atomic.AtomicInteger;

@Configuration
public class OpenTelemetryConfigSimple {

    @Autowired
    private MeterRegistry meterRegistry;

    private Counter apiRequestCounter;
    private Timer apiResponseTime;
    private Gauge kafkaClusterHealthGauge;
    private final AtomicInteger kafkaClusterHealthValue = new AtomicInteger(1);

    @PostConstruct
    public void initializeMetrics() {
        // Create custom metrics
        apiRequestCounter = Counter.builder("api_requests_total")
                .description("Total number of API requests")
                .register(meterRegistry);

        apiResponseTime = Timer.builder("api_response_time_seconds")
                .description("API response time in seconds")
                .register(meterRegistry);

        kafkaClusterHealthGauge = Gauge.builder("kafka_cluster_health", kafkaClusterHealthValue, AtomicInteger::doubleValue)
                .description("Kafka cluster health status (1=healthy, 0=unhealthy)")
                .register(meterRegistry);
    }

    @Bean
    public Counter apiRequestCounter() {
        return apiRequestCounter;
    }

    @Bean
    public Timer apiResponseTime() {
        return apiResponseTime;
    }

    @Bean
    public Gauge kafkaClusterHealthGauge() {
        return kafkaClusterHealthGauge;
    }
}
