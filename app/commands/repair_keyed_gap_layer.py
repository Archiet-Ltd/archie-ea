"""Repair Gap rows written through the keyed route with the wrong layer."""

import click

from app.extensions import db
from app.models.archimate_core import ArchiMateElement
from app.services.archimate_validity_service import _TYPE_LAYER, _normalize_type


@click.command("repair-keyed-gap-layer")
@click.option(
    "--apply",
    is_flag=True,
    default=False,
    help="Apply the layer repair (default is a dry run).",
)
def repair_keyed_gap_layer(apply):
    """Find keyed-route Gap rows stored in the wrong layer and optionally fix them."""
    target_layer = _TYPE_LAYER.get(_normalize_type("Gap"))
    if target_layer is None:
        raise click.ClickException("No layer is configured for Gap elements.")

    org_ids = [
        row[0]
        for row in db.session.query(ArchiMateElement.organization_id)
        .filter(
            ArchiMateElement.type == "Gap",
            ArchiMateElement.layer == "motivation",
            ArchiMateElement.source_kind == "assistant",
            ArchiMateElement.source_ref.isnot(None),
            ArchiMateElement.source_ref != "",
        )
        .distinct()
        .all()
    ]

    total = 0
    for org_id in org_ids:
        rows = (
            ArchiMateElement.query.filter_by(
                type="Gap",
                organization_id=org_id,
                layer="motivation",
                source_kind="assistant",
            )
            .filter(
                ArchiMateElement.source_ref.isnot(None),
                ArchiMateElement.source_ref != "",
            )
            .all()
        )
        for row in rows:
            total += 1
            if apply:
                row.layer = target_layer
                click.echo(
                    f"updated {row.id} (org={org_id}) layer motivation -> {target_layer}"
                )
            else:
                click.echo(
                    f"would update {row.id} (org={org_id}) layer motivation -> {target_layer}"
                )

    if apply:
        db.session.commit()
        click.echo(f"{total} updated")
    else:
        click.echo(f"{total} would update")
