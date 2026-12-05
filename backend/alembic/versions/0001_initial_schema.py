"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-05
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('cricketers',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('batting', sa.Integer(), nullable=False),
    sa.Column('bowling', sa.Integer(), nullable=False),
    sa.Column('base_price_units', sa.Integer(), nullable=False),
    sa.Column('tier', sa.String(length=12), nullable=False),
    sa.Column('nation', sa.String(length=40), nullable=False),
    sa.CheckConstraint("role IN ('BATTER','BOWLER','WICKETKEEPER','ALL_ROUNDER')", name='ck_cricketers_role'),
    sa.CheckConstraint('base_price_units > 0', name='ck_cricketers_base_price'),
    sa.CheckConstraint('batting BETWEEN 0 AND 100', name='ck_cricketers_batting'),
    sa.CheckConstraint('bowling BETWEEN 0 AND 100', name='ck_cricketers_bowling'),
    sa.CheckConstraint('rating BETWEEN 0 AND 100', name='ck_cricketers_rating'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('username', sa.String(length=32), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('is_admin', sa.Boolean(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email'),
    sa.UniqueConstraint('username')
    )
    op.create_table('rooms',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('host_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=6), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('settings', sa.JSON(), nullable=False),
    sa.Column('next_lot_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.Column('created_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.Column('started_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.Column('completed_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.CheckConstraint("status IN ('LOBBY','RUNNING','COMPLETED','CANCELLED')", name='ck_rooms_status'),
    sa.CheckConstraint('version >= 0', name='ck_rooms_version'),
    sa.ForeignKeyConstraint(['host_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code')
    )
    op.create_index('ix_rooms_status', 'rooms', ['status'], unique=False)
    op.create_table('lots',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('cricketer_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('sequence', sa.Integer(), nullable=False),
    sa.Column('round', sa.Integer(), nullable=False),
    sa.Column('highest_bid_id', sa.Integer(), nullable=True),
    sa.Column('opened_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.Column('deadline', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.Column('closed_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.Column('open_room_id', sa.Integer(), sa.Computed("(case when status = 'OPEN' then room_id end)", persisted=True), nullable=True),
    sa.CheckConstraint("status IN ('PENDING','OPEN','SOLD','UNSOLD')", name='ck_lots_status'),
    sa.ForeignKeyConstraint(['cricketer_id'], ['cricketers.id'], ),
    # No CASCADE here: MySQL forbids referential actions on a base column of a stored generated column.
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('open_room_id', name='uq_lots_one_open_per_room'),
    sa.UniqueConstraint('room_id', 'sequence', name='uq_lots_room_sequence')
    )
    op.create_index('ix_lots_room_status_deadline', 'lots', ['room_id', 'status', 'deadline'], unique=False)
    op.create_table('teams',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('budget_units', sa.Integer(), nullable=False),
    sa.Column('is_ready', sa.Boolean(), server_default='0', nullable=False),
    sa.Column('joined_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.CheckConstraint('budget_units >= 0', name='ck_teams_budget_nonnegative'),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('room_id', 'name', name='uq_teams_room_name'),
    sa.UniqueConstraint('room_id', 'user_id', name='uq_teams_room_user')
    )
    op.create_index('ix_teams_user_id', 'teams', ['user_id'], unique=False)
    op.create_table('ws_tickets',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.Column('used_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=True),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_table('bids',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('lot_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('amount_units', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.CheckConstraint('amount_units > 0', name='ck_bids_amount_positive'),
    sa.ForeignKeyConstraint(['lot_id'], ['lots.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('team_id', 'request_id', name='uq_bids_team_request')
    )
    op.create_index('ix_bids_lot_created', 'bids', ['lot_id', 'created_at'], unique=False)
    # lots <-> bids reference each other, so this key is added once both tables exist.
    op.create_foreign_key('fk_lots_highest_bid', 'lots', 'bids', ['highest_bid_id'], ['id'])
    op.create_table('lot_passes',
    sa.Column('lot_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.ForeignKeyConstraint(['lot_id'], ['lots.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('lot_id', 'team_id')
    )
    op.create_table('results',
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('score', sa.Numeric(precision=7, scale=2), nullable=False),
    sa.Column('rating_total', sa.Integer(), nullable=False),
    sa.Column('rank', sa.Integer(), nullable=True),
    sa.Column('eligible', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('room_id', 'team_id')
    )
    op.create_table('squad_entries',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('cricketer_id', sa.Integer(), nullable=False),
    sa.Column('lot_id', sa.Integer(), nullable=False),
    sa.Column('price_units', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime().with_variant(mysql.DATETIME(fsp=6), 'mysql'), nullable=False),
    sa.CheckConstraint('price_units > 0', name='ck_squad_entries_price'),
    sa.ForeignKeyConstraint(['cricketer_id'], ['cricketers.id'], ),
    sa.ForeignKeyConstraint(['lot_id'], ['lots.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('lot_id', name='uq_squad_entries_lot'),
    sa.UniqueConstraint('room_id', 'cricketer_id', name='uq_squad_entries_room_cricketer')
    )


def downgrade() -> None:
    op.drop_table('squad_entries')
    op.drop_table('results')
    op.drop_table('lot_passes')
    op.drop_constraint('fk_lots_highest_bid', 'lots', type_='foreignkey')
    op.drop_index('ix_bids_lot_created', table_name='bids')
    op.drop_table('bids')
    op.drop_table('ws_tickets')
    op.drop_index('ix_teams_user_id', table_name='teams')
    op.drop_table('teams')
    op.drop_index('ix_lots_room_status_deadline', table_name='lots')
    op.drop_table('lots')
    op.drop_index('ix_rooms_status', table_name='rooms')
    op.drop_table('rooms')
    op.drop_table('users')
    op.drop_table('cricketers')
