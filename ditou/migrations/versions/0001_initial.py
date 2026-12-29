"""initial"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("business_name", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("city", sa.String(), nullable=False),
        sa.Column("last_quote_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account")),
        sa.UniqueConstraint("email", name=op.f("uq_account_email")),
    )
    op.create_table(
        "customer",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["account.id"], name=op.f("fk_customer_account")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer")),
        sa.UniqueConstraint("account_id", "id", name=op.f("uq_customer_account_id_id")),
    )
    op.create_table(
        "login_session",
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"], ["account.id"], name=op.f("fk_login_session_account"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_login_session")),
    )
    op.create_index(op.f("ix_login_session_account_id"), "login_session", ["account_id"], unique=False)
    op.create_table(
        "service",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_service_unit_price")),
        sa.ForeignKeyConstraint(["account_id"], ["account.id"], name=op.f("fk_service_account")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service")),
    )
    op.create_index(op.f("ix_service_account_id"), "service", ["account_id"], unique=False)
    op.create_table(
        "quote",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("draft", "sent", "approved", "declined", name="status", native_enum=False, length=10),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("link_code", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'sent', 'approved', 'declined')", name=op.f("ck_quote_status")
        ),
        sa.ForeignKeyConstraint(
            ["account_id", "customer_id"],
            ["customer.account_id", "customer.id"],
            name=op.f("fk_quote_customer"),
        ),
        sa.ForeignKeyConstraint(["account_id"], ["account.id"], name="fk_quote_account"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quote")),
        sa.UniqueConstraint("account_id", "number", name=op.f("uq_quote_account_id_number")),
        sa.UniqueConstraint("link_code", name=op.f("uq_quote_link_code")),
    )
    op.create_index(
        op.f("ix_quote_account_id_customer_id"), "quote", ["account_id", "customer_id"], unique=False
    )
    op.create_table(
        "quote_event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "before",
            sa.Enum("draft", "sent", "approved", "declined", name="status", native_enum=False, length=10),
            nullable=True,
        ),
        sa.Column(
            "after",
            sa.Enum("draft", "sent", "approved", "declined", name="status", native_enum=False, length=10),
            nullable=False,
        ),
        sa.Column(
            "actor",
            sa.Enum("account", "customer", name="actor", native_enum=False, length=10),
            nullable=False,
        ),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["quote_id"], ["quote.id"], name=op.f("fk_quote_event_quote"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quote_event")),
    )
    op.create_index(op.f("ix_quote_event_quote_id"), "quote_event", ["quote_id"], unique=False)
    op.create_table(
        "quote_version",
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("payment_terms", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("valid_days", sa.Integer(), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("valid_days > 0", name=op.f("ck_quote_version_valid_days")),
        sa.ForeignKeyConstraint(
            ["quote_id"], ["quote.id"], name=op.f("fk_quote_version_quote"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("quote_id", "number", name=op.f("pk_quote_version")),
    )
    op.create_table(
        "quote_item",
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_quote_item_quantity")),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_quote_item_unit_price")),
        sa.ForeignKeyConstraint(
            ["quote_id", "version"],
            ["quote_version.quote_id", "quote_version.number"],
            name=op.f("fk_quote_item_quote_version"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("quote_id", "version", "position", name=op.f("pk_quote_item")),
    )


def downgrade() -> None:
    op.drop_table("quote_item")
    op.drop_table("quote_version")
    op.drop_index(op.f("ix_quote_event_quote_id"), table_name="quote_event")
    op.drop_table("quote_event")
    op.drop_index(op.f("ix_quote_account_id_customer_id"), table_name="quote")
    op.drop_table("quote")
    op.drop_index(op.f("ix_service_account_id"), table_name="service")
    op.drop_table("service")
    op.drop_index(op.f("ix_login_session_account_id"), table_name="login_session")
    op.drop_table("login_session")
    op.drop_table("customer")
    op.drop_table("account")
