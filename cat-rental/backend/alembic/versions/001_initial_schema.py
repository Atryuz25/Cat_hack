"""initial schema

Revision ID: 001
Revises: 
Create Date: 2026-07-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Customers table
    op.create_table(
        'customers',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )

    # Sites table
    op.create_table(
        'sites',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('customer_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('lat', sa.Float(), nullable=False),
        sa.Column('lon', sa.Float(), nullable=False),
        sa.Column('radius_km', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Operators table
    op.create_table(
        'operators',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('customer_id', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Users table
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('username', sa.String(), nullable=False),
        sa.Column('password_hash', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('customer_id', sa.String(), nullable=True),
        sa.Column('dealer_id', sa.String(), nullable=True),
        sa.Column('site_ids', sa.JSON(), nullable=False),
        sa.Column('failed_attempts', sa.Integer(), nullable=False),
        sa.Column('locked_until', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('username')
    )

    # Equipment table
    op.create_table(
        'equipment',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('spec_tonnes', sa.Float(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('current_site_id', sa.String(), nullable=True),
        sa.Column('day_rate_inr', sa.Integer(), nullable=False),
        sa.Column('total_engine_hours', sa.Float(), nullable=False),
        sa.Column('last_service_hours', sa.Float(), nullable=False),
        sa.Column('lat', sa.Float(), nullable=True),
        sa.Column('lon', sa.Float(), nullable=True),
        sa.Column('last_source_confirm_at', sa.DateTime(), nullable=True),
        sa.Column('last_human_confirm_at', sa.DateTime(), nullable=True),
        sa.Column('sources_seen_24h', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['current_site_id'], ['sites.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Requests table
    op.create_table(
        'requests',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.String(), nullable=False),
        sa.Column('equipment_type', sa.String(), nullable=False),
        sa.Column('min_spec_tonnes', sa.Float(), nullable=False),
        sa.Column('start_date', sa.DateTime(), nullable=False),
        sa.Column('end_date', sa.DateTime(), nullable=False),
        sa.Column('expected_hours_day', sa.Float(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('allocated_equipment_id', sa.String(), nullable=True),
        sa.Column('validation_note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['allocated_equipment_id'], ['equipment.id'], ),
        sa.ForeignKeyConstraint(['site_id'], ['sites.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Rentals table
    op.create_table(
        'rentals',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('equipment_id', sa.String(), nullable=False),
        sa.Column('site_id', sa.String(), nullable=True),
        sa.Column('operator_id', sa.String(), nullable=True),
        sa.Column('request_id', sa.Integer(), nullable=True),
        sa.Column('check_in_at', sa.DateTime(), nullable=True),
        sa.Column('expected_return_at', sa.DateTime(), nullable=True),
        sa.Column('check_out_at', sa.DateTime(), nullable=True),
        sa.Column('day_rate_inr', sa.Integer(), nullable=False),
        sa.Column('dispatched_at', sa.DateTime(), nullable=True),
        sa.Column('expected_arrival_by', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['equipment_id'], ['equipment.id'], ),
        sa.ForeignKeyConstraint(['operator_id'], ['operators.id'], ),
        sa.ForeignKeyConstraint(['request_id'], ['requests.id'], ),
        sa.ForeignKeyConstraint(['site_id'], ['sites.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Intents table
    op.create_table(
        'intents',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('rental_id', sa.Integer(), nullable=False),
        sa.Column('job_type', sa.String(), nullable=False),
        sa.Column('expected_hours_day', sa.Float(), nullable=False),
        sa.Column('expected_days', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['rental_id'], ['rentals.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Usage logs table
    op.create_table(
        'usage_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('equipment_id', sa.String(), nullable=False),
        sa.Column('rental_id', sa.Integer(), nullable=True),
        sa.Column('date', sa.DateTime(), nullable=False),
        sa.Column('engine_hours', sa.Float(), nullable=False),
        sa.Column('idle_hours', sa.Float(), nullable=False),
        sa.Column('fuel_liters', sa.Float(), nullable=False),
        sa.Column('lat', sa.Float(), nullable=True),
        sa.Column('lon', sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(['equipment_id'], ['equipment.id'], ),
        sa.ForeignKeyConstraint(['rental_id'], ['rentals.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Condition logs table
    op.create_table(
        'condition_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('rental_id', sa.Integer(), nullable=False),
        sa.Column('phase', sa.String(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('photo_b64', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['rental_id'], ['rentals.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Flags table
    op.create_table(
        'flags',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('equipment_id', sa.String(), nullable=False),
        sa.Column('rental_id', sa.Integer(), nullable=True),
        sa.Column('flag_type', sa.String(), nullable=False),
        sa.Column('diagnosis', sa.Text(), nullable=False),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('severity', sa.String(), nullable=False),
        sa.Column('exposure_inr', sa.Integer(), nullable=False),
        sa.Column('evidence', sa.JSON(), nullable=True),
        sa.Column('audience', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('dismissed_reason', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['equipment_id'], ['equipment.id'], ),
        sa.ForeignKeyConstraint(['rental_id'], ['rentals.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Forecasts table
    op.create_table(
        'forecasts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('site_id', sa.String(), nullable=False),
        sa.Column('equipment_type', sa.String(), nullable=False),
        sa.Column('week_start', sa.DateTime(), nullable=False),
        sa.Column('predicted_units', sa.Float(), nullable=False),
        sa.Column('actual_units', sa.Float(), nullable=True),
        sa.Column('error', sa.Float(), nullable=True),
        sa.Column('corrected_units', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['site_id'], ['sites.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    # Events table
    op.create_table(
        'events',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('entity_type', sa.String(), nullable=False),
        sa.Column('entity_id', sa.String(), nullable=False),
        sa.Column('event_type', sa.String(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('actor_role', sa.String(), nullable=False),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('events')
    op.drop_table('forecasts')
    op.drop_table('flags')
    op.drop_table('condition_logs')
    op.drop_table('usage_logs')
    op.drop_table('intents')
    op.drop_table('rentals')
    op.drop_table('requests')
    op.drop_table('equipment')
    op.drop_table('users')
    op.drop_table('operators')
    op.drop_table('sites')
    op.drop_table('customers')
