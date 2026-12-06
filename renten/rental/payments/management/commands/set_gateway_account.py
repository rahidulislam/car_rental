import os
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from renten.rental.payments import adapters
from renten.rental.payments.domain import GatewayError
from renten.rental.payments.services import PaymentService
from renten.shared.actors import ActorRef
from renten.shared.clock import SystemClock


class Command(BaseCommand):
    help = (
        "Store the company's merchant credentials for a gateway, sealed. "
        "Values come from environment variables named <GATEWAY>_<FIELD> "
        "(for EPS: EPS_MERCHANT_ID, EPS_STORE_ID, EPS_USERNAME, EPS_PASSWORD, "
        "EPS_HASH_KEY, optional EPS_FALLBACK_EMAIL), never from the command "
        "line, so they stay out of shell history."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("gateway", help="adapter code, e.g. eps")
        parser.add_argument(
            "--live",
            action="store_true",
            help="use the gateway's live system (default: its sandbox)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        code: str = options["gateway"]
        try:
            required, optional = adapters.credential_fields(code)
        except GatewayError as error:
            raise CommandError(str(error)) from error
        values = {
            name: os.environ[var]
            for name in (*required, *optional)
            if (var := f"{code.upper()}_{name.upper()}") in os.environ
        }
        try:
            account = PaymentService(SystemClock()).configure_gateway(
                code,
                values,
                live=options["live"],
                by=ActorRef.system("set_gateway_account"),
            )
        except GatewayError as error:
            raise CommandError(str(error)) from error
        mode = "LIVE" if account.is_live else "sandbox"
        self.stdout.write(f"{code} account ...{account.hint} saved ({mode})")
