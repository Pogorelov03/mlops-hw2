
import os

import psycopg


def load_features(feature_id: str):

    with psycopg.connect(
        host=os.environ["DB_HOST"],
        port=5432,
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=3,
        options="-c statement_timeout=3000"
    ) as connection:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT pixels
                FROM features
                WHERE feature_id = %s
                """,
                (feature_id,)
            )

            row = cursor.fetchone()

    if row is None:
        return None

    return row[0]
