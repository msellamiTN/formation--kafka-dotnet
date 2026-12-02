package com.data2ai.kafka.serialization.avro;

import com.data2ai.kafka.serialization.model.Transaction;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import io.confluent.kafka.serializers.KafkaAvroDeserializer;
import io.confluent.kafka.serializers.KafkaAvroSerializer;
import jakarta.annotation.PreDestroy;
import org.apache.avro.Schema;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.clients.producer.RecordMetadata;
import org.apache.kafka.common.serialization.StringSerializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.ByteBuffer;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

/**
 * Pipeline Avro réel — équivalent Java de l'AvroSerializer python (TP M2i : gestion des schémas).
 *
 * Format wire Confluent : [magic byte 0x00][schema id — 4B big-endian][payload Avro binaire].
 * Le schéma est auto-enregistré sous le sujet {@code {topic}-value} à la 1re sérialisation.
 * Apicurio expose l'API compatible Confluent sous {@code /apis/ccompat/v7}.
 */
@Service
public class AvroSerializationService {

    private static final Logger log = LoggerFactory.getLogger(AvroSerializationService.class);

    public static final String TRANSACTION_AVRO_SCHEMA =
        "{"
        + "\"type\": \"record\","
        + "\"name\": \"Transaction\","
        + "\"namespace\": \"ebanking\","
        + "\"doc\": \"Transaction E-Banking — schéma Avro v1 (TP M2i : gestion des schémas)\","
        + "\"fields\": ["
        + "{\"name\": \"transactionId\", \"type\": \"string\"},"
        + "{\"name\": \"customerId\", \"type\": \"string\"},"
        + "{\"name\": \"fromAccount\", \"type\": \"string\"},"
        + "{\"name\": \"toAccount\", \"type\": \"string\"},"
        + "{\"name\": \"amount\", \"type\": \"double\"},"
        + "{\"name\": \"currency\", \"type\": \"string\", \"default\": \"EUR\"},"
        + "{\"name\": \"type\", \"type\": \"int\"},"
        + "{\"name\": \"description\", \"type\": [\"null\", \"string\"], \"default\": null},"
        + "{\"name\": \"timestamp\", \"type\": \"string\"}"
        + "]"
        + "}";

    private final String topic;
    private final KafkaProducer<String, GenericRecord> producer;
    private final KafkaAvroSerializer serializer;
    private final KafkaAvroDeserializer deserializer;
    private final Schema schema;
    private final ObjectMapper objectMapper = new ObjectMapper()
            .registerModule(new JavaTimeModule());

    public AvroSerializationService(
            @Value("${KAFKA_BOOTSTRAP_SERVERS:localhost:9092}") String bootstrapServers,
            @Value("${SCHEMA_REGISTRY_URL:http://localhost:8081}") String registryUrl,
            @Value("${app.kafka.topic.avro:banking.transactions.avro}") String topic) {
        this.topic = topic;
        if (!registryUrl.contains("/apis/ccompat")) {
            registryUrl = registryUrl.replaceAll("/+$", "") + "/apis/ccompat/v7";
        }
        this.schema = new Schema.Parser().parse(TRANSACTION_AVRO_SCHEMA);

        Map<String, Object> serdeConfig = Map.of(
                "schema.registry.url", registryUrl,
                "auto.register.schemas", true,
                "use.latest.version", false);
        this.serializer = new KafkaAvroSerializer();
        this.serializer.configure(serdeConfig, false);
        this.deserializer = new KafkaAvroDeserializer();
        this.deserializer.configure(serdeConfig, false);

        Properties props = new Properties();
        props.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        props.put(ProducerConfig.CLIENT_ID_CONFIG, "ebanking-avro-producer");
        props.put(ProducerConfig.ACKS_CONFIG, "all");
        props.put(ProducerConfig.ENABLE_IDEMPOTENCE_CONFIG, true);
        props.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        props.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, KafkaAvroSerializer.class);
        props.put("schema.registry.url", registryUrl);
        this.producer = new KafkaProducer<>(props);
    }

    private GenericRecord toRecord(Transaction tx) {
        GenericRecord record = new GenericData.Record(schema);
        record.put("transactionId", tx.getTransactionId());
        record.put("customerId", tx.getCustomerId());
        record.put("fromAccount", tx.getFromAccount());
        record.put("toAccount", tx.getToAccount());
        record.put("amount", tx.getAmount() != null ? tx.getAmount().doubleValue() : 0.0);
        record.put("currency", tx.getCurrency() != null ? tx.getCurrency() : "EUR");
        record.put("type", tx.getType() != null ? tx.getType().ordinal() : 0);
        record.put("description", tx.getDescription());
        record.put("timestamp", tx.getTimestamp() != null ? tx.getTimestamp().toString() : Instant.now().toString());
        return record;
    }

    /** Produit une transaction encodée en Avro binaire via le Schema Registry. */
    public Map<String, Object> produce(Transaction tx) throws Exception {
        if (tx.getTransactionId() == null) {
            tx.setTransactionId(UUID.randomUUID().toString());
        }
        if (tx.getTimestamp() == null) {
            tx.setTimestamp(Instant.now());
        }
        GenericRecord record = toRecord(tx);
        RecordMetadata meta = producer.send(
                new ProducerRecord<>(topic, tx.getCustomerId(), record)).get(10, TimeUnit.SECONDS);
        log.info("Avro transaction sent: {} | partition={} offset={}",
                tx.getTransactionId(), meta.partition(), meta.offset());

        Map<String, Object> result = new HashMap<>();
        result.put("message", "Avro transaction produced");
        result.put("topic", meta.topic());
        result.put("partition", meta.partition());
        result.put("offset", meta.offset());
        result.put("transactionId", tx.getTransactionId());
        result.put("subject", topic + "-value");
        return result;
    }

    /** Sérialise puis désérialise en mémoire — démontre le format wire Avro et compare les tailles JSON/Avro. */
    public Map<String, Object> roundtrip(Transaction tx) throws Exception {
        if (tx.getTransactionId() == null) {
            tx.setTransactionId(UUID.randomUUID().toString());
        }
        if (tx.getTimestamp() == null) {
            tx.setTimestamp(Instant.now());
        }
        GenericRecord record = toRecord(tx);
        byte[] raw = serializer.serialize(topic, record);
        Object decoded = deserializer.deserialize(topic, raw);
        byte[] jsonBytes = objectMapper.writeValueAsBytes(tx);

        Map<String, Object> wire = new HashMap<>();
        wire.put("magicByte", String.format("0x%02x", raw[0] & 0xff));
        wire.put("schemaId", ByteBuffer.wrap(raw, 1, 4).getInt());
        wire.put("headerHex", toHex(raw, 5));
        wire.put("avroPayloadBytes", raw.length - 5);
        wire.put("jsonBytes", jsonBytes.length);
        wire.put("compressionRatio",
                String.format("%.1f%%", 100.0 * (raw.length - 5) / jsonBytes.length));

        Map<String, Object> result = new HashMap<>(wire);
        result.put("decoded", decoded.toString());
        result.put("schemaSubject", topic + "-value");
        return result;
    }

    /** Le schéma Avro v1 utilisé par le pipeline (enregistré sous {@code {topic}-value}). */
    public Map<String, Object> schema() throws Exception {
        Map<String, Object> result = new HashMap<>();
        result.put("subject", topic + "-value");
        result.put("schema", objectMapper.readValue(TRANSACTION_AVRO_SCHEMA, Object.class));
        return result;
    }

    private static String toHex(byte[] raw, int len) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < Math.min(len, raw.length); i++) {
            if (i > 0) sb.append(' ');
            sb.append(String.format("%02x", raw[i] & 0xff));
        }
        return sb.toString();
    }

    @PreDestroy
    public void close() {
        producer.close();
        serializer.close();
        deserializer.close();
    }
}
