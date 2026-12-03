# LAB 2.1A (Java) : Advanced Serialization - E-Banking Transactions

<!-- nav-java -->
> ☕ **Piste Java** : [⬅️ lab 1.3c — commit manuel](../../../../day-01-foundations/module-03-consumer/lab-1.3c-consumer-manual-commit/java/README.md) · [📖 lab (multi-langages)](../README.md) · [🏠 index](../../../../README.md) · [module 05 — Streams ➡️](../../../../day-03-integration/module-05-kafka-streams-ksqldb/java/README.md)



> 🧭 **Choix de la piste / autres langages** : [retour au README du lab](../README.md)

## ⏱️ Estimated Duration: 45 minutes

## 🏦 E-Banking Context

In a modern bank, every transaction must be **reliably serialized** to ensure data integrity between systems. Day 01 used raw JSON, but in production this poses critical problems:

- ❌ **No validation**: producers can send any JSON
- ❌ **Fragile evolution**: adding fields breaks existing consumers  
- ❌ **Performance**: JSON is verbose (~2x larger than Avro)
- ❌ **No contract**: no compatibility guarantee between producer and consumer

In this lab, you'll implement **robust typed serialization** with validation and schema evolution management.

---

## 📊 Architecture

### Advanced Serialization Pipeline

```mermaid
flowchart LR
    subgraph Clients["🏦 Banking Clients"]
        Web["🌐 Web Banking"]
        Mobile["📱 Mobile App"]
        Swagger["🧪 Swagger/OpenAPI"]
    end

    subgraph API["🚀 Spring Boot API"]
        TC["TransactionsController"]
        SER["Typed Serializer"]
        DES["Typed Deserializer"]
        KPS["KafkaProducerService"]
        KCS["KafkaConsumerService"]
    end

    subgraph Kafka["🔥 Kafka"]
        T["📋 banking.transactions"]
        V1["📋 Schema V1"]
        V2["📋 Schema V2"]
    end

    subgraph Consumers["📥 Downstream Consumers"]
        FR["🔍 Fraud Detection"]
        BAL["💰 Balance Calculation"]
        AUD["📋 Audit / Compliance"]
    end

    Web --> TC
    Mobile --> TC
    Swagger --> TC
    TC --> SER
    TC --> DES
    SER --> KPS
    KPS --> T
    T --> KCS
    KCS --> DES
    DES --> FR
    DES --> BAL
    DES --> AUD

    style API fill:#e8f5e8,stroke:#388e3c
    style Kafka fill:#fff3e0,stroke:#f57c00
    style Consumers fill:#e3f2fd,stroke:#1976d2
```

---

## 🏗️ Project Structure

```
java/
├── src/main/java/com/data2ai/kafka/serialization/
│   ├── EBankingSerializationApplication.java
│   ├── avro/
│   │   └── AvroSerializationService.java      ← Step 10 (TP M2i Avro)
│   ├── config/
│   │   └── KafkaConfig.java
│   ├── model/
│   │   ├── Transaction.java                   (TransactionType / TransactionStatus sont des enums internes)
│   │   └── TransactionV2.java
│   ├── producer/
│   │   └── SerializationProducerService.java
│   ├── consumer/
│   │   └── SerializationConsumerService.java
│   ├── controller/
│   │   ├── TransactionController.java
│   │   └── RootController.java
│   └── dto/
│       └── CreateTransactionRequest.java
├── src/main/resources/
│   └── application.yml
└── pom.xml
```

---

## 📋 Implementation Steps

### Step 1: Maven Configuration (`pom.xml`)

> **⚠️ Important**: Ensure the Spring Boot Maven plugin is properly configured to create an executable JAR:

```xml
<plugin>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-maven-plugin</artifactId>
    <version>${spring-boot.version}</version>
    <executions>
        <execution>
            <goals>
                <goal>repackage</goal>
            </goals>
        </execution>
    </executions>
</plugin>
```

### Step 2: Transaction Model (`model/Transaction.java`)

```java
@Data
@NoArgsConstructor
@AllArgsConstructor
@JsonInclude(JsonInclude.Include.NON_NULL)
public class Transaction {
    private String transactionId;
    private String customerId;
    private String fromAccount;
    private String toAccount;
    private BigDecimal amount;
    private String currency;
    private TransactionType type;
    private TransactionStatus status;
    private Instant timestamp;
    private String description;
    
    // Schema evolution - new field in V2
    private String category;
    private Map<String, Object> metadata;
    
    @PrePersist
    public void prePersist() {
        if (transactionId == null) {
            transactionId = UUID.randomUUID().toString();
        }
        if (timestamp == null) {
            timestamp = Instant.now();
        }
        if (status == null) {
            status = TransactionStatus.PENDING;
        }
    }
}

public enum TransactionType {
    WITHDRAWAL, PAYMENT, CARD_PAYMENT, TRANSFER, 
    INTERNATIONAL_TRANSFER, BILL_PAYMENT, DEPOSIT
}

public enum TransactionStatus {
    PENDING, COMPLETED, FAILED, CANCELLED
}
```

### Step 3: Custom JSON Serializer (`serializer/TransactionSerializer.java`)

```java
@Component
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
        return serializeToBytes(data);
    }

    // ⚠️ LE point clé : seule cette surcharge donne accès aux headers du record.
    // La signature à 2 arguments ne peut PAS attacher de headers — un
    // `new RecordHeaders()` construit ici serait jeté sans jamais atteindre Kafka.
    @Override
    public byte[] serialize(String topic, Headers headers, Transaction data) {
        if (data == null) {
            return null;
        }
        // Les headers sont attachés AU RECORD — vérifiables côté consumer !
        headers.add("schema-version", "1.0".getBytes(StandardCharsets.UTF_8));
        headers.add("content-type", "application/json".getBytes(StandardCharsets.UTF_8));
        return serializeToBytes(data);
    }

    private byte[] serializeToBytes(Transaction data) {
        if (data == null) {
            return null;
        }
        try {
            // Validate before serialization — le contrat est enforced AVANT le broker
            validateTransaction(data);
            
            String json = objectMapper.writeValueAsString(data);
            log.debug("Serialized transaction: {} | Size: {} bytes", 
                     data.getTransactionId(), json.getBytes().length);
            
            return json.getBytes();
        } catch (Exception e) {
            log.error("Failed to serialize transaction: {}", data.getTransactionId(), e);
            throw new SerializationException("Failed to serialize transaction", e);
        }
    }
    
    private void validateTransaction(Transaction transaction) {
        if (transaction.getTransactionId() == null || transaction.getTransactionId().isEmpty()) {
            throw new IllegalArgumentException("Transaction ID is required");
        }
        if (transaction.getCustomerId() == null || transaction.getCustomerId().isEmpty()) {
            throw new IllegalArgumentException("Customer ID is required");
        }
        if (transaction.getAmount() == null || transaction.getAmount().compareTo(BigDecimal.ZERO) <= 0) {
            throw new IllegalArgumentException("Amount must be positive");
        }
        if (transaction.getCurrency() == null || transaction.getCurrency().isEmpty()) {
            throw new IllegalArgumentException("Currency is required");
        }
        if (transaction.getType() == null) {
            throw new IllegalArgumentException("Transaction type is required");
        }
    }
    
    @Override
    public void close() {
        // Cleanup if needed
    }
}
```

### Step 4: Custom JSON Deserializer (`serializer/TransactionDeserializer.java`)

```java
@Component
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
        if (data == null) {
            return null;
        }
        
        try {
            String json = new String(data);
            Transaction transaction = objectMapper.readValue(json, Transaction.class);
            
            // Schema evolution handling
            handleSchemaEvolution(transaction);
            
            log.debug("Deserialized transaction: {} | Schema version: {}", 
                     transaction.getTransactionId(), getSchemaVersion(data));
            
            return transaction;
        } catch (JsonProcessingException e) {
            log.error("Failed to deserialize JSON: {}", new String(data), e);
            throw new SerializationException("Failed to deserialize transaction", e);
        } catch (Exception e) {
            log.error("Unexpected error during deserialization", e);
            throw new SerializationException("Unexpected error during deserialization", e);
        }
    }
    
    private void handleSchemaEvolution(Transaction transaction) {
        // Handle backward compatibility
        if (transaction.getCategory() == null) {
            // Default category for old schema versions
            transaction.setCategory("GENERAL");
        }
        
        if (transaction.getMetadata() == null) {
            transaction.setMetadata(new HashMap<>());
        }
    }
    
    private String getSchemaVersion(Headers headers) {
        // Lit le header écrit par le serializer — la boucle est bouclée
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
```

> ✅ **Ces classes sont réellement câblées** — `KafkaConfig.java` utilise
> `TransactionSerializer`/`TransactionDeserializer` comme `VALUE_SERIALIZER`/
> `VALUE_DESERIALIZER`. Votre validation rejette donc vraiment les transactions
> invalides avant le broker, et vos headers voyagent avec chaque message.
> Test : produisez une transaction, consommez-la, et inspectez les headers
> (`schema-version: 1.0`) — la preuve que VOTRE code est dans le chemin.

### Step 5: Producer Service (`producer/SerializationProducerService.java`)

```java
@Service
@Slf4j
public class SerializationProducerService {
    
    private final KafkaTemplate<String, Transaction> kafkaTemplate;
    private final ObjectMapper objectMapper;
    
    @Value("${app.kafka.topic:banking.transactions}")
    private String topic;
    
    public SerializationProducerService(KafkaTemplate<String, Transaction> kafkaTemplate,
                                     ObjectMapper objectMapper) {
        this.kafkaTemplate = kafkaTemplate;
        this.objectMapper = objectMapper;
    }
    
    public CompletableFuture<SendResult<String, Transaction>> sendTransaction(Transaction transaction) {
        try {
            // Set transaction metadata
            transaction.setTransactionId(UUID.randomUUID().toString());
            transaction.setTimestamp(Instant.now());
            transaction.setStatus(TransactionStatus.PENDING);
            
            // Use customer ID as key for partitioning
            String key = transaction.getCustomerId();
            
            log.info("Sending transaction: {} | Amount: {} {} | Customer: {} | Type: {}",
                    transaction.getTransactionId(),
                    transaction.getAmount(),
                    transaction.getCurrency(),
                    transaction.getCustomerId(),
                    transaction.getType());

            ListenableFuture<SendResult<String, Transaction>> future = kafkaTemplate.send(topic, key, transaction);
            
            // Add callback for async handling
            future.addCallback(
                result -> {
                    transaction.setStatus(TransactionStatus.COMPLETED);
                    log.info("Transaction sent successfully: {} | Partition: {} | Offset: {}",
                            transaction.getTransactionId(),
                            result.getRecordMetadata().partition(),
                            result.getRecordMetadata().offset());
                },
                failure -> {
                    transaction.setStatus(TransactionStatus.FAILED);
                    log.error("Failed to send transaction: {} | Error: {}",
                            transaction.getTransactionId(),
                            failure.getMessage());
                }
            );

            return future.toCompletableFuture();
        } catch (Exception e) {
            log.error("Error preparing transaction for Kafka", e);
            throw new RuntimeException("Failed to prepare transaction", e);
        }
    }
    
    public void sendTransactionWithSchemaV2(TransactionV2 transactionV2) {
        try {
            // Convert V2 to V1 for backward compatibility
            Transaction transaction = convertV2ToV1(transactionV2);
            sendTransaction(transaction);
        } catch (Exception e) {
            log.error("Failed to send V2 transaction", e);
            throw new RuntimeException("Failed to send V2 transaction", e);
        }
    }
    
    private Transaction convertV2ToV1(TransactionV2 v2) {
        Transaction v1 = new Transaction();
        v1.setTransactionId(v2.getTransactionId());
        v1.setCustomerId(v2.getCustomerId());
        v1.setFromAccount(v2.getFromAccount());
        v1.setToAccount(v2.getToAccount());
        v1.setAmount(v2.getAmount());
        v1.setCurrency(v2.getCurrency());
        v1.setType(v2.getType());
        v1.setStatus(v2.getStatus());
        v1.setTimestamp(v2.getTimestamp());
        v1.setDescription(v2.getDescription());
        
        // Map new V2 fields to metadata
        if (v1.getMetadata() == null) {
            v1.setMetadata(new HashMap<>());
        }
        v1.getMetadata().put("priority", v2.getPriority());
        v1.getMetadata().put("riskScore", v2.getRiskScore());
        v1.setCategory(v2.getCategory());
        
        return v1;
    }
}
```

### Step 6: Consumer Service (`consumer/SerializationConsumerService.java`)

```java
@Service
@Slf4j
public class SerializationConsumerService {
    
    private final AtomicInteger processedCount = new AtomicInteger(0);
    private final AtomicInteger errorCount = new AtomicInteger(0);
    private final Map<String, AtomicInteger> schemaVersionCounts = new ConcurrentHashMap<>();
    
    @KafkaListener(
        topics = "${app.kafka.topic:banking.transactions}",
        groupId = "serialization-consumer-group",
        containerFactory = "kafkaListenerContainerFactory"
    )
    public void consumeTransaction(
            @Payload Transaction transaction,
            @Header Map<String, Object> headers) {
        
        try {
            log.info("Processing transaction: {} | Amount: {} {} | Customer: {}",
                    transaction.getTransactionId(),
                    transaction.getAmount(),
                    transaction.getCurrency(),
                    transaction.getCustomerId());
            
            // Process transaction
            processTransaction(transaction);
            
            // Track schema version
            String schemaVersion = (String) headers.getOrDefault("schema-version", "unknown");
            schemaVersionCounts.computeIfAbsent(schemaVersion, k -> new AtomicInteger(0))
                              .incrementAndGet();
            
            processedCount.incrementAndGet();
            
            log.info("Transaction processed successfully: {} | Total processed: {}",
                    transaction.getTransactionId(), processedCount.get());
            
        } catch (Exception e) {
            errorCount.incrementAndGet();
            log.error("Failed to process transaction: {} | Error: {}",
                    transaction.getTransactionId(), e.getMessage(), e);
            throw e; // Re-throw to trigger Kafka retry mechanism
        }
    }
    
    private void processTransaction(Transaction transaction) {
        // Simulate business logic
        log.debug("Validating transaction: {}", transaction.getTransactionId());
        
        // Business validation
        if (transaction.getAmount().compareTo(new BigDecimal("10000")) > 0) {
            log.warn("Large transaction detected: {} | Amount: {}",
                    transaction.getTransactionId(), transaction.getAmount());
        }
        
        // Simulate processing time
        try {
            Thread.sleep(100);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        
        log.debug("Transaction validation completed: {}", transaction.getTransactionId());
    }
    
    public Map<String, Object> getStatistics() {
        Map<String, Object> stats = new HashMap<>();
        stats.put("processed", processedCount.get());
        stats.put("errors", errorCount.get());
        stats.put("successRate", calculateSuccessRate());
        stats.put("schemaVersions", schemaVersionCounts.entrySet().stream()
                .collect(Collectors.toMap(
                    Map.Entry::getKey,
                    e -> e.getValue().get()
                )));
        stats.put("timestamp", Instant.now().toString());
        return stats;
    }
    
    private double calculateSuccessRate() {
        int total = processedCount.get() + errorCount.get();
        return total > 0 ? (double) processedCount.get() / total * 100 : 0.0;
    }
}
```

### Step 7: REST Controller (`controller/TransactionController.java`)

```java
@RestController
@RequestMapping("/api/v1")
@Slf4j
public class TransactionController {
    
    private final SerializationProducerService producerService;
    private final SerializationConsumerService consumerService;
    
    public TransactionController(SerializationProducerService producerService,
                               SerializationConsumerService consumerService) {
        this.producerService = producerService;
        this.consumerService = consumerService;
    }
    
    @PostMapping("/transactions")
    public ResponseEntity<Map<String, String>> createTransaction(@RequestBody CreateTransactionRequest request) {
        Transaction transaction = new Transaction();
        transaction.setFromAccount(request.getFromAccount());
        transaction.setToAccount(request.getToAccount());
        transaction.setAmount(request.getAmount());
        transaction.setCurrency(request.getCurrency());
        transaction.setType(request.getType());
        transaction.setDescription(request.getDescription());
        transaction.setCustomerId(request.getCustomerId());
        transaction.setCategory(request.getCategory());
        
        try {
            producerService.sendTransaction(transaction);
            return ResponseEntity.ok(Map.of(
                "message", "Transaction submitted for processing",
                "status", "PENDING",
                "transactionId", transaction.getTransactionId()
            ));
        } catch (Exception e) {
            log.error("Failed to submit transaction", e);
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                    .body(Map.of("error", "Failed to submit transaction"));
        }
    }
    
    @PostMapping("/transactions/v2")
    public ResponseEntity<Map<String, String>> createTransactionV2(@RequestBody TransactionV2 transactionV2) {
        try {
            producerService.sendTransactionWithSchemaV2(transactionV2);
            return ResponseEntity.ok(Map.of(
                "message", "V2 Transaction submitted for processing",
                "status", "PENDING",
                "transactionId", transactionV2.getTransactionId()
            ));
        } catch (Exception e) {
            log.error("Failed to submit V2 transaction", e);
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                    .body(Map.of("error", "Failed to submit V2 transaction"));
        }
    }
    
    @PostMapping("/transactions/batch")
    public ResponseEntity<Map<String, Object>> createTransactionsBatch(@RequestBody List<CreateTransactionRequest> requests) {
        List<CompletableFuture<SendResult<String, Transaction>>> futures = new ArrayList<>();
        AtomicInteger successCount = new AtomicInteger(0);
        AtomicInteger failureCount = new AtomicInteger(0);

        for (CreateTransactionRequest request : requests) {
            Transaction transaction = new Transaction();
            transaction.setFromAccount(request.getFromAccount());
            transaction.setToAccount(request.getToAccount());
            transaction.setAmount(request.getAmount());
            transaction.setCurrency(request.getCurrency());
            transaction.setType(request.getType());
            transaction.setDescription(request.getDescription());
            transaction.setCustomerId(request.getCustomerId());
            transaction.setCategory(request.getCategory());

            CompletableFuture<SendResult<String, Transaction>> future = producerService.sendTransaction(transaction);
            futures.add(future);
            
            future.thenAccept(result -> successCount.incrementAndGet())
                    .exceptionally(throwable -> {
                        failureCount.incrementAndGet();
                        return null;
                    });
        }

        // Wait for all to complete
        CompletableFuture.allOf(futures.toArray(new CompletableFuture[0])).join();

        return ResponseEntity.ok(Map.of(
            "total", requests.size(),
            "success", successCount.get(),
            "failed", failureCount.get(),
            "message", "Batch processing completed"
        ));
    }
    
    @GetMapping("/transactions/statistics")
    public ResponseEntity<Map<String, Object>> getStatistics() {
        return ResponseEntity.ok(consumerService.getStatistics());
    }
    
    @GetMapping("/health")
    public ResponseEntity<Map<String, String>> health() {
        return ResponseEntity.ok(Map.of(
            "status", "UP",
            "service", "EBanking Serialization API",
            "timestamp", Instant.now().toString()
        ));
    }
}
```

### Step 8: Kafka Configuration (`config/KafkaConfig.java`)

```java
@Configuration
@EnableKafka
@Slf4j
public class KafkaConfig {
    
    @Value("${spring.kafka.bootstrap-servers}")
    private String bootstrapServers;
    
    @Bean
    public ProducerFactory<String, Transaction> producerFactory() {
        Map<String, Object> configProps = new HashMap<>();
        configProps.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        configProps.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        configProps.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, TransactionSerializer.class);
        configProps.put(ProducerConfig.ACKS_CONFIG, "all");
        configProps.put(ProducerConfig.RETRIES_CONFIG, 3);
        configProps.put(ProducerConfig.LINGER_MS_CONFIG, 10);
        configProps.put(ProducerConfig.BATCH_SIZE_CONFIG, 16384);
        configProps.put(ProducerConfig.COMPRESSION_TYPE_CONFIG, "snappy");
        
        return new DefaultKafkaProducerFactory<>(configProps);
    }
    
    @Bean
    public KafkaTemplate<String, Transaction> kafkaTemplate() {
        return new KafkaTemplate<>(producerFactory());
    }
    
    @Bean
    public ConsumerFactory<String, Transaction> consumerFactory() {
        Map<String, Object> configProps = new HashMap<>();
        configProps.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        configProps.put(ConsumerConfig.GROUP_ID_CONFIG, "serialization-consumer-group");
        configProps.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
        configProps.put(ConsumerConfig.VALUE_DESERIALIZER_CLASS_CONFIG, TransactionDeserializer.class);
        configProps.put(ConsumerConfig.AUTO_OFFSET_RESET_CONFIG, "earliest");
        configProps.put(ConsumerConfig.ENABLE_AUTO_COMMIT_CONFIG, false);
        configProps.put(ConsumerConfig.MAX_POLL_RECORDS_CONFIG, 100);
        configProps.put(ConsumerConfig.SESSION_TIMEOUT_MS_CONFIG, 30000);
        configProps.put(ConsumerConfig.HEARTBEAT_INTERVAL_MS_CONFIG, 10000);
        
        return new DefaultKafkaConsumerFactory<>(configProps);
    }
    
    @Bean
    public ConcurrentKafkaListenerContainerFactory<String, Transaction> kafkaListenerContainerFactory() {
        ConcurrentKafkaListenerContainerFactory<String, Transaction> factory = 
            new ConcurrentKafkaListenerContainerFactory<>();
        factory.setConsumerFactory(consumerFactory());
        factory.getContainerProperties().setAckMode(AckMode.MANUAL_IMMEDIATE);
        factory.setConcurrency(3);
        
        return factory;
    }
}
```

### Step 9: Application Configuration (`application.yml`)

```yaml
server:
  port: 8080

spring:
  application:
    name: ebanking-serialization-java
  
  kafka:
    bootstrap-servers: ${KAFKA_BOOTSTRAP_SERVERS:localhost:9092}
    producer:
      key-serializer: org.apache.kafka.common.serialization.StringSerializer
      value-serializer: com.data2ai.kafka.serialization.serializer.TransactionSerializer
      acks: all
      retries: 3
      linger-ms: 10
      batch-size: 16384
      compression-type: snappy
    consumer:
      group-id: serialization-consumer-group
      key-deserializer: org.apache.kafka.common.serialization.StringDeserializer
      value-deserializer: com.data2ai.kafka.serialization.serializer.TransactionDeserializer
      auto-offset-reset: earliest
      enable-auto-commit: false
      max-poll-records: 100
      session-timeout-ms: 30000
      heartbeat-interval-ms: 10000

app:
  kafka:
    topic: ${KAFKA_TOPIC:banking.transactions}

logging:
  level:
    com.data2ai.kafka.serialization: INFO
    org.apache.kafka: WARN
    org.springframework.kafka: WARN
```

---

### Step 10: Avro & Schema Registry (`avro/AvroSerializationService.java`) — TP M2i

> 🎯 **Programme M2i — Jour 2 matin** : *« Définition d'un schéma Avro, enregistrement dans
> Schema Registry, et production de messages Avro »*. Dans cette étape vous écrivez le pipeline
> Avro complet : schéma, sérialiseur Confluent, production binaire, et inspection du format wire.

#### 10.1 Why Avro?

JSON is self-describing: every message repeats field names (`"transactionId":`, `"amount":`…)
and types are implicit. Avro separates the **schema** (stored once in the Schema Registry)
from the **payload** (compact binary, no field names). Consumers read the schema id embedded
in each message and fetch the schema from the registry — producers and consumers can evolve
independently within compatibility rules.

#### 10.2 The Confluent wire format — anatomy

Every Avro message on the topic is framed like this:

```
┌─────────────┬──────────────────────┬─────────────────────────┐
│ magic byte  │ schema id (4 bytes)  │ Avro binary payload     │
│    0x00     │    big-endian        │ (no field names!)       │
└─────────────┴──────────────────────┴─────────────────────────┘
   1 byte           4 bytes                  variable
```

The magic byte `0x00` is the format version. The schema id references the registry —
a consumer reads it, downloads the schema once, caches it, and decodes the binary payload.

#### 10.3 Define the Avro schema

Write the schema as a constant — it will be auto-registered under the subject
`banking.transactions.avro-value` the first time a message is serialized:

```java
public static final String TRANSACTION_AVRO_SCHEMA =
    "{"
    + "\"type\": \"record\","
    + "\"name\": \"Transaction\","
    + "\"namespace\": \"ebanking\","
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
```

**Key points to notice:**
- `currency` has a **default** — schema evolution starts here: readers missing the field use `"EUR"`
- `description` is a **union type** `["null", "string"]` — nullable fields must be unions in Avro
- `type` is a plain `int` (enum ordinal) — compact but positional; a real project would use an Avro `enum`

#### 10.4 Write the Avro service

Create `avro/AvroSerializationService.java`. The dependencies are already in the pom
(`org.apache.avro:avro` + `io.confluent:kafka-avro-serializer`):

```java
package com.data2ai.kafka.serialization.avro;

import com.data2ai.kafka.serialization.model.Transaction;
import io.confluent.kafka.serializers.KafkaAvroDeserializer;
import io.confluent.kafka.serializers.KafkaAvroSerializer;
import jakarta.annotation.PreDestroy;
import org.apache.avro.Schema;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.serialization.StringSerializer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class AvroSerializationService {

    // TRANSACTION_AVRO_SCHEMA constant from 10.3 here...

    private final KafkaProducer<String, GenericRecord> producer;
    private final KafkaAvroSerializer serializer;
    private final KafkaAvroDeserializer deserializer;
    private final Schema schema;

    public AvroSerializationService(
            @Value("${KAFKA_BOOTSTRAP_SERVERS:localhost:9092}") String bootstrapServers,
            @Value("${SCHEMA_REGISTRY_URL:http://localhost:8081}") String registryUrl,
            @Value("${app.kafka.topic.avro:banking.transactions.avro}") String topic) {
        // Apicurio exposes the Confluent-compatible API under /apis/ccompat/v7 —
        // KafkaAvroSerializer calls /subjects etc. relative to this base URL.
        if (!registryUrl.contains("/apis/ccompat")) {
            registryUrl = registryUrl.replaceAll("/+$", "") + "/apis/ccompat/v7";
        }
        this.schema = new Schema.Parser().parse(TRANSACTION_AVRO_SCHEMA);

        Map<String, Object> serdeConfig = Map.of(
                "schema.registry.url", registryUrl,
                "auto.register.schemas", true,   // registers {topic}-value on first use
                "use.latest.version", false);
        this.serializer = new KafkaAvroSerializer();
        this.serializer.configure(serdeConfig, false);   // false = value serializer
        this.deserializer = new KafkaAvroDeserializer();
        this.deserializer.configure(serdeConfig, false);

        Properties props = new Properties();
        props.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        props.put(ProducerConfig.ACKS_CONFIG, "all");
        props.put(ProducerConfig.ENABLE_IDEMPOTENCE_CONFIG, true);
        props.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        props.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, KafkaAvroSerializer.class);
        props.put("schema.registry.url", registryUrl);
        this.producer = new KafkaProducer<>(props);
    }
}
```

> ⚠️ **Common mistake**: pointing `schema.registry.url` at the Apicurio root (`http://schema-registry:8081`).
> The native Apicurio API is incompatible with the Confluent client — you must use the
> compatibility endpoint **`/apis/ccompat/v7`**. Symptoms otherwise: 404s on `/subjects` and
> serialization failures.

#### 10.5 Convert Transaction → GenericRecord

We use `GenericRecord` (schema-driven, no code generation). Alternative: generate typed classes
with the `avro-maven-plugin` — see exercise 3.

```java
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
    record.put("timestamp", tx.getTimestamp() != null
        ? tx.getTimestamp().toString() : Instant.now().toString());
    return record;
}
```

Every `put` must match the schema type — a wrong type throws `AvroTypeException` **at
serialization time**, before anything reaches the broker. That is the contract enforcement
JSON never gives you.

#### 10.6 Produce + roundtrip with wire inspection

```java
public Map<String, Object> produce(Transaction tx) throws Exception {
    // ... (id/timestamp defaults) ...
    GenericRecord record = toRecord(tx);
    RecordMetadata meta = producer.send(
        new ProducerRecord<>(topic, tx.getCustomerId(), record)).get(10, TimeUnit.SECONDS);
    // return topic / partition / offset / subject
}

public Map<String, Object> roundtrip(Transaction tx) throws Exception {
    GenericRecord record = toRecord(tx);
    byte[] raw = serializer.serialize(topic, record);     // full wire frame

    String magicByte = String.format("0x%02x", raw[0] & 0xff);
    int schemaId = ByteBuffer.wrap(raw, 1, 4).getInt();   // 4 bytes big-endian
    int avroBytes = raw.length - 5;
    int jsonBytes = objectMapper.writeValueAsBytes(tx).length;

    Object decoded = deserializer.deserialize(topic, raw);
    // return anatomy + size comparison + decoded record
}
```

> 🧠 **This is the heart of the TP**: learners see with their own eyes that the 5-byte header
> (`00 00 00 00 07` for schema id 7) precedes a payload **smaller than the JSON** — typically
> 60-70% of the JSON size for this schema, because field names are not repeated.

> ⚠️ **Jackson trap**: a bare `new ObjectMapper()` cannot serialize `java.time.Instant`
> (`Transaction.timestamp`) — it throws `InvalidDefinitionException`. Register the time module
> (dependency already in the pom):
>
> ```java
> private final ObjectMapper objectMapper = new ObjectMapper()
>         .registerModule(new JavaTimeModule());   // com.fasterxml.jackson.datatype.jsr310
> ```

#### 10.7 REST endpoints

Add three endpoints to `TransactionController` (service injected via constructor):

```java
@PostMapping("/transactions/avro")
public ResponseEntity<Map<String, Object>> createTransactionAvro(
        @RequestBody CreateTransactionRequest request) { /* build Transaction → avroService.produce() */ }

@PostMapping("/transactions/avro/roundtrip")
public ResponseEntity<Map<String, Object>> avroRoundtrip(
        @RequestBody CreateTransactionRequest request) { /* avroService.roundtrip() */ }

@GetMapping("/transactions/avro/schema")
public ResponseEntity<Map<String, Object>> avroSchema() { /* avroService.schema() */ }
```

#### 10.8 Test the Avro pipeline

```bash
# 1. Inspect the wire format — serialize + deserialize in memory
curl -X POST http://localhost:8080/api/v1/transactions/avro/roundtrip \
  -H "Content-Type: application/json" \
  -d '{
    "fromAccount": "FR763000100012345689",
    "toAccount": "FR763000100098765421",
    "amount": 1000.00, "currency": "EUR", "type": "TRANSFER",
    "description": "Avro TP", "customerId": "CUST-001"
  }'
```

Expected response — note the anatomy fields:

```json
{
  "magicByte": "0x00",
  "schemaId": 1,
  "headerHex": "00 00 00 00 01",
  "avroPayloadBytes": 96,
  "jsonBytes": 262,
  "compressionRatio": "36.6%",
  "decoded": "{\"transactionId\": \"...\", ...}",
  "schemaSubject": "banking.transactions.avro-value"
}
```

```bash
# 2. Produce a real Avro message to the topic
curl -X POST http://localhost:8080/api/v1/transactions/avro \
  -H "Content-Type: application/json" -d '{ ... same payload ... }'

# 3. The schema used by the pipeline
curl http://localhost:8080/api/v1/transactions/avro/schema

# 4. Verify the schema was auto-registered in the registry
curl http://localhost:8081/apis/ccompat/v7/subjects
# → [ ..., "banking.transactions.avro-value", ... ]

# 5. Consume raw and see the binary framing yourself
docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic banking.transactions.avro \
  --from-beginning --max-messages 1 | xxd | head -5
# The first 5 bytes are the wire header: 00 then the schema id.
```

#### 10.9 Exercises

1. **Schema evolution (backward)**: add an optional field `channel` (type `["null","string"]`,
   default `null`) to the schema. Produce a message with the new schema, then read it with the
   old consumer. Why doesn't it break? What compatibility mode protects this?
2. **Break the contract on purpose**: in `toRecord`, put `amount` as a `String` (`"1000"`).
   Observe the `AvroTypeException`. At which exact moment is it raised — produce or serialize?
   Why is this better than a consumer-side failure?
3. **Generated classes**: configure `org.apache.avro:avro-maven-plugin` in the pom to generate
   a typed `Transaction` class from a `.avsc` file. Rewrite `toRecord` using the generated builder.
   Compare with the `GenericRecord` approach — what do you gain, what do you lose?
4. **Compatibility policy**: query `GET /apis/ccompat/v7/config` on the registry. Change the
   compatibility level to `FULL` and re-run exercise 1 removing the default — what happens?

---

## 🚀 Deployment

### Local Development

#### 1. Start the application

```bash
cd java
mvn spring-boot:run
```

#### 2. Test serialization

```bash
# Create a transaction with V1 schema
curl -X POST http://localhost:8080/api/v1/transactions \
  -H "Content-Type: application/json" \
  -d '{
    "fromAccount": "FR763000100012345689",
    "toAccount": "FR763000100098765421",
    "amount": 1000.00,
    "currency": "EUR",
    "type": "TRANSFER",
    "description": "Test serialization",
    "customerId": "CUST-001",
    "category": "BANK_TRANSFER"
  }'

# Create a transaction with V2 schema (new fields)
curl -X POST http://localhost:8080/api/v1/transactions/v2 \
  -H "Content-Type: application/json" \
  -d '{
    "transactionId": "TX-V2-001",
    "customerId": "CUST-002",
    "fromAccount": "FR763000100022222222",
    "toAccount": "FR763000100033333333",
    "amount": 2000.00,
    "currency": "EUR",
    "type": "INTERNATIONAL_TRANSFER",
    "description": "V2 transaction with new fields",
    "status": "PENDING",
    "category": "INTERNATIONAL",
    "priority": "HIGH",
    "riskScore": 85
  }'

# View statistics
curl http://localhost:8080/api/v1/transactions/statistics
```

### OpenShift Sandbox — Option A: S2I Binary Build

> **🎯 Objective**: This deployment validates **advanced serialization patterns** in a cloud environment:
> - **Custom serializers/deserializers** with validation
> - **Schema evolution** handling (V1 → V2 compatibility)
> - **Performance comparison** between JSON and typed serialization
> - **Schema version tracking** and monitoring

#### 1. Build and Deployment

```bash
cd day-02-development/module-04-advanced-patterns/lab-2.1a-serialization/java

# Create BuildConfig (with explicit image stream)
oc new-build --image-stream="openshift/java:openjdk-17-ubi8" --binary=true --name=ebanking-serialization-java

# Build from local source
oc start-build ebanking-serialization-java --from-dir=. --follow

# Deploy
oc new-app ebanking-serialization-java
```

#### 2. Configure Environment Variables

```bash
oc set env deployment/ebanking-serialization-java \
  SERVER_PORT=8080 \
  KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 \
  KAFKA_TOPIC=banking.transactions
```

#### 3. Create Edge Route

```bash
oc create route edge ebanking-serialization-java-secure \
  --service=ebanking-serialization-java --port=8080-tcp
```

#### 4. Verify Deployment

```bash
# Get public URL
URL=$(oc get route ebanking-serialization-java-secure -o jsonpath='{.spec.host}')

# Health check
curl -k "https://$URL/api/v1/health"

# Test V1 serialization
curl -k -X POST "https://$URL/api/v1/transactions" \
  -H "Content-Type: application/json" \
  -d '{
    "fromAccount":"FR763000100012345689",
    "toAccount":"FR763000100098765421",
    "amount":1000.00,
    "currency":"EUR",
    "type":"TRANSFER",
    "description":"Test serialization",
    "customerId":"CUST-001",
    "category":"BANK_TRANSFER"
  }'

# Test V2 serialization
curl -k -X POST "https://$URL/api/v1/transactions/v2" \
  -H "Content-Type: application/json" \
  -d '{
    "transactionId":"TX-V2-001",
    "customerId":"CUST-002",
    "fromAccount":"FR763000100022222222",
    "toAccount":"FR763000100033333333",
    "amount":2000.00,
    "currency":"EUR",
    "type":"INTERNATIONAL_TRANSFER",
    "description":"V2 transaction",
    "status":"PENDING",
    "category":"INTERNATIONAL",
    "priority":"HIGH",
    "riskScore":85
  }'
```

#### 5. ✅ Success Criteria

```bash
# Pod running?
oc get pod -l deployment=ebanking-serialization-java
# Expected: STATUS=Running, READY=1/1

# API accessible?
curl -k -s "https://$URL/api/v1/health"
# Expected: {"status":"UP",...}

# Messages in Kafka?
oc exec kafka-0 -- /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic banking.transactions \
  --from-beginning \
  --max-messages 5
```

#### 6. Automated Script

```bash
# Bash
./scripts/bash/deploy-and-test-2.1a-java.sh

# PowerShell
.\scripts\powershell\deploy-and-test-2.1a-java.ps1
```

---

## 🧪 Tests

### Test Scenarios

```bash
URL=$(oc get route ebanking-serialization-java-secure -o jsonpath='{.spec.host}')

# 1. Health check
curl -k -s "https://$URL/api/v1/health"

# 2. V1 Schema Transaction
curl -k -X POST "https://$URL/api/v1/transactions" \
  -H "Content-Type: application/json" \
  -d '{"fromAccount":"FR763000100012345689","toAccount":"FR763000100098765421","amount":1000.00,"currency":"EUR","type":"TRANSFER","description":"V1 test","customerId":"CUST-001","category":"BANK_TRANSFER"}'

# 3. V2 Schema Transaction
curl -k -X POST "https://$URL/api/v1/transactions/v2" \
  -H "Content-Type: application/json" \
  -d '{"transactionId":"TX-V2-001","customerId":"CUST-002","fromAccount":"FR763000100022222222","toAccount":"FR763000100033333333","amount":2000.00,"currency":"EUR","type":"INTERNATIONAL_TRANSFER","description":"V2 test","status":"PENDING","category":"INTERNATIONAL","priority":"HIGH","riskScore":85}'

# 4. Batch Transactions
curl -k -X POST "https://$URL/api/v1/transactions/batch" \
  -H "Content-Type: application/json" \
  -d '[
    {"fromAccount":"FR763000100012345689","toAccount":"FR763000100098765421","amount":100.00,"currency":"EUR","type":"PAYMENT","description":"Batch 1","customerId":"CUST-001","category":"PAYMENT"},
    {"fromAccount":"FR763000100022222222","toAccount":"FR763000100033333333","amount":200.00,"currency":"EUR","type":"DEPOSIT","description":"Batch 2","customerId":"CUST-002","category":"DEPOSIT"}
  ]'

# 5. Statistics
curl -k -s "https://$URL/api/v1/transactions/statistics"
```

### Schema Evolution Validation

```bash
# Verify messages in Kafka with schema information
oc exec kafka-0 -- /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 \
  --topic banking.transactions \
  --from-beginning \
  --max-messages 10 \
  --property print.headers=true
```

---

## 📋 API Endpoints

| Method | Endpoint | Description |
| ------- | -------- | ----------- |
| `POST` | `/api/v1/transactions` | Create V1 transaction |
| `POST` | `/api/v1/transactions/v2` | Create V2 transaction (schema evolution) |
| `POST` | `/api/v1/transactions/batch` | Create multiple transactions |
| `GET` | `/api/v1/transactions/statistics` | Serialization statistics |
| `GET` | `/api/v1/health` | Health check |

---

## 🎯 Key Concepts Explained

### Custom Serializers

**Benefits**:
- **Type safety**: Compile-time validation
- **Performance**: Optimized for your domain objects
- **Validation**: Business rules before serialization
- **Headers**: Add metadata (schema version, content type)

### Schema Evolution Strategies

| Strategy | Compatibility | Use Case |
|----------|----------------|----------|
| **BACKWARD** | New consumers read old data | Add optional fields |
| **FORWARD** | Old consumers read new data | Remove optional fields |
| **FULL** | Both directions | Add/remove optional fields only |

### Performance Comparison

| Format | Size (1KB JSON) | Serialization Speed | Schema Evolution |
| ------ | --------------- | ------------------- | ---------------- |
| **Raw JSON** | 1000 bytes | Fast | Manual |
| **Typed JSON** | ~1000 bytes | Medium | Built-in |
| **Avro** | ~400 bytes | Fast | Registry |

---

## 🔧 Troubleshooting

### Common Issues

1. **Serialization Errors**
   - Check field validation in serializer
   - Verify JSON structure matches Java model
   - Check for null values in required fields

2. **Schema Evolution Issues**
   - Ensure backward compatibility
   - Handle missing fields with defaults
   - Track schema versions in headers

3. **Performance Issues**
   - Monitor message sizes
   - Check serialization overhead
   - Consider Avro for large volumes

---

## ✅ Lab Validation

At the end of this lab, you should be able to:

- [ ] Implement custom serializers/deserializers
- [ ] Add validation before serialization
- [ ] Handle schema evolution (V1 → V2)
- [ ] Deploy on OpenShift with S2I
- [ ] Monitor schema version usage
- [ ] Compare performance of different serialization approaches

---

## 📚 Resources

- [Spring Kafka Serializers](https://spring.io/projects/spring-kafka/reference/html/#serdes)
- [Kafka Custom Serializers](https://kafka.apache.org/documentation/#serialization)
- [Schema Evolution Best Practices](https://www.confluent.io/blog/schema-registry-avro-best-practices/)
