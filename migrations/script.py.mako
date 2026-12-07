"""${message}."""

import sqlalchemy as sa
from alembic import op
${imports if imports else ""}

from velofy import config as pkg_config


revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}

% if branch_labels:
branch_labels = ${repr(branch_labels)}
% endif
% if depends_on:
depends_on = ${repr(depends_on)}
% endif


def upgrade():
    """Upgrade to the next revision."""
    ${upgrades if upgrades else "pass"}


def downgrade():
    """Downgrade to the previous revision."""
    ${downgrades if downgrades else "pass"}
