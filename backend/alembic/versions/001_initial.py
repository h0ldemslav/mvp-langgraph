from alembic import op
from sqlalchemy import sa

revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('person_id', sa.String(length=100), nullable=False),
        sa.Column('first_name', sa.String(length=100), nullable=False),
        sa.Column('last_name', sa.String(length=100), nullable=False),
        sa.Column('birth_date', sa.Date(), nullable=True),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('phone', sa.String(length=50), nullable=True),
        sa.Column('unit', sa.String(length=255), nullable=True),
        sa.Column('is_admin', sa.Boolean(), nullable=False, default=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_person_id'), 'users', ['person_id'], unique=True)

    op.create_table(
        'events',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('start_date', sa.DateTime(), nullable=False),
        sa.Column('end_date', sa.DateTime(), nullable=False),
        sa.Column('registration_starts_at', sa.DateTime(), nullable=False),
        sa.Column('registration_ends_at', sa.DateTime(), nullable=False),
        sa.Column('program_selection_starts_at', sa.DateTime(), nullable=True),
        sa.Column('program_selection_ends_at', sa.DateTime(), nullable=True),
        sa.Column('max_capacity', sa.Integer(), nullable=True),
        sa.Column('max_group_size', sa.Integer(), nullable=True),
        sa.Column('main_organizer_user_id', sa.UUID(), nullable=True),
        sa.Column('allowed_roles', sa.String(length=255), nullable=False, default='participant,group_leader'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['main_organizer_user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

def downgrade() -> None:
    op.drop_table('events')
    op.drop_index(op.f('ix_users_person_id'), table_name='users')
    op.drop_table('users')
