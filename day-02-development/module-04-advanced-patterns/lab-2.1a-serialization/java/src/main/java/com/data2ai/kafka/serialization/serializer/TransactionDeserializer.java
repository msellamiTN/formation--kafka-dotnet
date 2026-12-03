package com.data2ai.kafka.serialization.serializer;

import com.data2ai.kafka.serialization.model.Transaction;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;
import org.apache.kafka.common.errors.SerializationException;
import org.apache.kafka.common.header.Header;
import org.apache.kafka.common.header.Headers;
import org.apache.kafka.common.serialization.Deserializer;

import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/**
 * Deserializer JSON custom avec gestion de l'évolution de schéma
 * et lecture du header schema-version écrit par le serializer.
 */
@Slf4j
public class TransactionDeserializer implements Deserializer<Transaction> {

    private final ObjectMapper objectMapper;

    public TransactionDeserializer() {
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
    public Transaction deserialize(String topic, byte[] data) {
        return deserializeFromBytes(data, null);
    }

    @Override
    public Transaction deserialize(String topic, Headers headers, byte[] data) {
        return deserializeFromBytes(data, headers);
    }

    private Transaction deserializeFromBytes(byte[] data, Headers headers) {
        if (data == null) {
            return null;
        }
        try {
            String json = new String(data, StandardCharsets.UTF_8);
            Transaction transaction = objectMapper.readValue(json, Transaction.class);

            handleSchemaEvolution(transaction);

            log.debug("Deserialized transaction: {} | Schema version: {}",
                    transaction.getTransactionId(), getSchemaVersion(headers));
            return transaction;
        } catch (Exception e) {
            log.error("Failed to deserialize transaction", e);
            throw new SerializationException("Failed to deserialize transaction", e);
        }
    }

    private void handleSchemaEvolution(Transaction transaction) {
        // Backward compatibility : les anciennes versions n'ont pas category/metadata
        if (transaction.getCategory() == null) {
            transaction.setCategory("GENERAL");
        }
        if (transaction.getMetadata() == null) {
            transaction.setMetadata(new HashMap<>());
        }
    }

    private String getSchemaVersion(Headers headers) {
        if (headers != null) {
            Header header = headers.lastHeader("schema-version");
            if (header != null && header.value() != null) {
                return new String(header.value(), StandardCharsets.UTF_8);
            }
        }
        return "unknown";
    }

    @Override
    public void close() {
        // Cleanup if needed
    }
}
