from kafka import KafkaConsumer

from app.consumer import CONSUMER_CONFIG


def test_kafka_accepts_the_consumer_settings():
    # An explicit api_version means no broker is contacted, but the settings
    # are still validated. An invalid combination raises here.
    consumer = KafkaConsumer(
        bootstrap_servers="localhost:1",
        api_version=(2, 6),
        **CONSUMER_CONFIG,
    )
    consumer.close(autocommit=False)
