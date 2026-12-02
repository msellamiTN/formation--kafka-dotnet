package com.data2ai.kafka.connect;

import org.apache.kafka.connect.data.Schema;
import org.apache.kafka.connect.source.SourceRecord;
import org.apache.kafka.connect.source.SourceTask;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.UUID;

/**
 * La tâche de génération — c'est elle qui produit réellement les données.
 *
 * Cycle de vie : le worker appelle start() une fois, poll() en boucle, stop() à l'arrêt.
 * poll() est le seul point d'entrée du flux — il doit être non-bloquant à long terme
 * (un petit sleep est toléré pour le pacing) et retourner null/une liste vide quand
 * il n'y a rien à émettre.
 */
public class BankingTransactionSourceTask extends SourceTask {

    private static final Logger log = LoggerFactory.getLogger(BankingTransactionSourceTask.class);

    private static final String[] CUSTOMERS = {
            "CUST-101", "CUST-102", "CUST-103", "CUST-104", "CUST-105"};
    private static final String[] TYPES = {
            "TRANSFER", "PAYMENT", "WITHDRAWAL", "DEPOSIT", "CARD_PAYMENT"};

    private final Random random = new Random();

    private String topic;
    private long intervalMs;
    private long lastEmit = 0L;

    @Override
    public void start(Map<String, String> props) {
        topic = props.getOrDefault(BankingTransactionSourceConnector.TOPIC_CONFIG, "connect.transactions");
        intervalMs = Long.parseLong(
                props.getOrDefault(BankingTransactionSourceConnector.INTERVAL_MS_CONFIG, "1000"));
        log.info("BankingTransactionSourceTask démarrée — topic={}, interval={}ms", topic, intervalMs);
    }

    @Override
    public List<SourceRecord> poll() {
        long wait = lastEmit + intervalMs - System.currentTimeMillis();
        if (wait > 0) {
            // Rien à émettre : petit sommeil de pacing et null — le worker rappellera poll()
            try {
                Thread.sleep(Math.min(wait, 100L));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            return null;
        }
        lastEmit = System.currentTimeMillis();

        String customerId = CUSTOMERS[random.nextInt(CUSTOMERS.length)];
        String type = TYPES[random.nextInt(TYPES.length)];
        double amount = Math.round((10 + random.nextDouble() * 1990) * 100.0) / 100.0;

        // Schéma-less : la valeur est une Map Java — le JsonConverter du worker
        // la sérialise en JSON. Pas de POJO, pas de Jackson dans notre jar.
        Map<String, Object> transaction = new HashMap<>();
        transaction.put("transactionId", UUID.randomUUID().toString());
        transaction.put("customerId", customerId);
        transaction.put("type", type);
        transaction.put("amount", amount);
        transaction.put("currency", "EUR");
        transaction.put("timestamp", Instant.now().toString());

        // SourceRecord sans sourcePartition/sourceOffset : notre source est sans état.
        // Un connecteur CDC ou fichier y mettrait sa position pour reprendre après crash.
        SourceRecord record = new SourceRecord(
                null, null,
                topic, null,
                Schema.STRING_SCHEMA, customerId,
                null, transaction);

        log.debug("Transaction générée : {} | {} | {} EUR", customerId, type, amount);
        return List.of(record);
    }

    @Override
    public void stop() {
        log.info("BankingTransactionSourceTask arrêtée");
    }

    @Override
    public String version() {
        return "1.0.0";
    }
}
