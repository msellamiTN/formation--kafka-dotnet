package com.data2ai.kafka.serialization.serializer;

import com.data2ai.kafka.serialization.model.Transaction;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;
import org.apache.kafka.common.errors.SerializationException;
import org.apache.kafka.common.header.Headers;
import org.apache.kafka.common.serialization.Serializer;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.Map;

/**
 * Serializer JSON custom avec validation métier et headers de versioning.
 *
 * Point clé : les headers ne peuvent être écrits que dans la surcharge
 * serialize(String, Headers, T) — la signature à 2 arguments n'y a pas accès.
 */
@Slf4j
public class TransactionSerializer implements Serializer<Transaction> {

    private final ObjectMapper objectMapper;

    public TransactionSerializer() {
        this.objectMapper = new ObjectMapper();
        this.objectMapper.registerModule(new JavaTimeModule());
        this.objectMapper.configure(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS, false);
        this.objectMapper.configure(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES, false);
    }

    @Override
    public void configure(Map<String, ?> configs, boolean isKey) {
        // Configuration if needed
    }

    @Override
    public byte[] serialize(String topic, Transaction data) {
        // Délégué par Kafka quand les headers ne sont pas accessibles
        return serializeToBytes(data);
    }

    @Override
    public byte[] serialize(String topic, Headers headers, Transaction data) {
        if (data == null) {
            return null;
        }
        // Les headers sont attachés AU RECORD — pas à un RecordHeaders jetable
        headers.add("schema-version", "1.0".getBytes(StandardCharsets.UTF_8));
        headers.add("content-type", "application/json".getBytes(StandardCharsets.UTF_8));
        return serializeToBytes(data);
    }

    private byte[] serializeToBytes(Transaction data) {
        if (data == null) {
            return null;
        }
        try {
            validateTransaction(data);
            String json = objectMapper.writeValueAsString(data);
            log.debug("Serialized transaction: {} | Size: {} bytes",
                    data.getTransactionId(), json.getBytes(StandardCharsets.UTF_8).length);
            return json.getBytes(StandardCharsets.UTF_8);
        } catch (SerializationException e) {
            throw e;
        } catch (Exception e) {
            log.error("Failed to serialize transaction: {}", data.getTransactionId(), e);
            throw new SerializationException("Failed to serialize transaction", e);
        }
    }

    private void validateTransaction(Transaction transaction) {
        if (transaction.getTransactionId() == null || transaction.getTransactionId().isEmpty()) {
            throw new SerializationException("Transaction ID is required");
        }
        if (transaction.getCustomerId() == null || transaction.getCustomerId().isEmpty()) {
            throw new SerializationException("Customer ID is required");
        }
        if (transaction.getAmount() == null || transaction.getAmount().compareTo(BigDecimal.ZERO) <= 0) {
            throw new SerializationException("Amount must be positive");
        }
        if (transaction.getCurrency() == null || transaction.getCurrency().isEmpty()) {
            throw new SerializationException("Currency is required");
        }
        if (transaction.getType() == null) {
            throw new SerializationException("Transaction type is required");
        }
    }

    @Override
    public void close() {
        // Cleanup if needed
    }
}
