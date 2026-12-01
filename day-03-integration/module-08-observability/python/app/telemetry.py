import logging
import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter

logger = logging.getLogger(__name__)

SERVICE_NAME = "Ebanking.Metrics"

# ── Prometheus counters (mêmes noms que le Meter .NET "Ebanking.Metrics") ──
MESSAGES_PROCESSED = Counter(
    "messages_processed", "Number of messages processed successfully"
)
MESSAGES_RETRIED = Counter("messages_retried", "Number of messages retried")
MESSAGES_DLT = Counter("messages_dlt", "Number of messages sent to DLT")
PROCESSING_ERRORS = Counter("processing_errors", "Number of processing errors")


def configure_tracing() -> trace.Tracer:
    """Configure le TracerProvider OpenTelemetry.

    Si OTEL_EXPORTER_OTLP_ENDPOINT est défini → export OTLP/HTTP (Jaeger,
    Tempo, OTel Collector). Sinon → spans locaux uniquement (utile pour
    observer les attributs dans les logs de debug).
    """
    resource = Resource.create(
        {
            "service.name": SERVICE_NAME,
            "service.version": "1.0.0",
            "deployment.environment": "openshift-sandbox",
            "service.instance.id": os.uname().nodename
            if hasattr(os, "uname")
            else os.getenv("HOSTNAME", "unknown"),
        }
    )
    provider = TracerProvider(resource=resource)

    otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter())
            )
            logger.info("OTel OTLP exporter configured → %s", otlp_endpoint)
        except Exception:
            logger.warning("Failed to configure OTLP exporter", exc_info=True)
    else:
        logger.info("OTEL_EXPORTER_OTLP_ENDPOINT not set — tracing local only")

    trace.set_tracer_provider(provider)
    return trace.get_tracer(SERVICE_NAME, "1.0.0")
