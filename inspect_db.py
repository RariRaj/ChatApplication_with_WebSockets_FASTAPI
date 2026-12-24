import asyncio

from sqlalchemy import inspect

from app.database import engine


def inspect_tables(connection):

    inspector = inspect(connection)

    tables = inspector.get_table_names()

    print("\nDATABASE TABLES")
    print("=" * 60)

    for table in tables:

        print(f"\nTable: {table}")
        print("-" * 60)

        columns = inspector.get_columns(table)

        for column in columns:

            print(
                f"Column: {column['name']} | "
                f"Type: {column['type']} | "
                f"Nullable: {column['nullable']}"
            )

        primary_key = inspector.get_pk_constraint(table)

        print(
            "\nPrimary key:",
            primary_key["constrained_columns"]
        )

        foreign_keys = inspector.get_foreign_keys(table)

        print("\nForeign keys:")

        for key in foreign_keys:

            print(
                f"{key['constrained_columns']} -> "
                f"{key['referred_table']}."
                f"{key['referred_columns']}"
            )

        print("\nUnique constraints:")

        for constraint in inspector.get_unique_constraints(table):

            print(constraint["column_names"])

        print("\nIndexes:")

        for index in inspector.get_indexes(table):

            print(
                index["name"],
                index["column_names"]
            )

        print("\nCheck constraints:")

        for constraint in inspector.get_check_constraints(table):

            print(constraint["sqltext"])


async def main():

    try:

        async with engine.connect() as connection:

            await connection.run_sync(inspect_tables)

    finally:

        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())