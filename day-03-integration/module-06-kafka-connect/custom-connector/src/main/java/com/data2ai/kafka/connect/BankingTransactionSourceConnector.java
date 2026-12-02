package com.data2ai.kafka.connect;

import org.apache.kafka.common.config.ConfigDef;
import org.apache.kafka.connect.connector.Task;
import org.apache.kafka.connect.source.SourceConnector;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Connecteur source custom — TP M2i « Développement d'un connecteur simple ».
 *
 * Génère des transactions bancaires factices à intervalle régulier et les produit
 * dans un topic. Le connecteur est la partie « orchestration » : il déclare la classe
 * de tâche, valide la configuration et répartit le travail entre les tasks.
 *
 * Points pédagogiques :
 *  - un connecteur ne produit JAMAIS de données lui-même — seules les tasks le font
 *  - taskConfigs() décide comment le travail se divise entre maxTasks workers
 *  - config() expose les paramètres visibles dans l'API REST /connectors
 */
public class BankingTransactionSourceConnector extends SourceConnector {

    public static final String TOPIC_CONFIG = "topic";
    public static final String INTERVAL_MS_CONFIG = "interval.ms";

    private static final ConfigDef CONFIG_DEF = new ConfigDef()
            .define(TOPIC_CONFIG, ConfigDef.Type.STRING, "connect.transactions",
                    ConfigDef.Importance.HIGH, "Topic cible des transactions générées")
            .define(INTERVAL_MS_CONFIG, ConfigDef.Type.LONG, 1000L,
                    ConfigDef.Range.atLeast(100L),
                    ConfigDef.Importance.MEDIUM, "Intervalle entre deux transactions (ms)");

    private Map<String, String> props;

    @Override
    public void start(Map<String, String> props) {
        this.props = new HashMap<>(props);
    }

    @Override
    public Class<? extends Task> taskClass() {
        return BankingTransactionSourceTask.class;
    }

    @Override
    public List<Map<String, String>> taskConfigs(int maxTasks) {
        // Un générateur n'a pas de source partitionnable (contrairement à un CDC ou
        // un connecteur de fichiers) : une seule task, quel que soit tasks.max.
        // Chaque task reçoit une COPIE indépendante de la configuration.
        List<Map<String, String>> configs = new ArrayList<>();
        configs.add(new HashMap<>(props));
        return configs;
    }

    @Override
    public void stop() {
        // Pas de ressource à libérer côté connecteur — c'est la task qui travaille
    }

    @Override
    public ConfigDef config() {
        return CONFIG_DEF;
    }

    @Override
    public String version() {
        return "1.0.0";
    }
}
