"""Small CLI wrappers for local setup and diagnostics."""

from __future__ import annotations

import argparse
import json
from typing import Any

from .config import ConfigError
from .plaid_client import PlaidAPIError
from .service import make_service


def print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description="Hermes Plaid local integration utility.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status")
    subparsers.add_parser("items")
    subparsers.add_parser("accounts")
    subparsers.add_parser("liabilities")
    subparsers.add_parser("refresh-liabilities")
    subparsers.add_parser("investment-holdings")
    subparsers.add_parser("refresh-investment-holdings")

    sandbox = subparsers.add_parser("sandbox-create-item")
    sandbox.add_argument("--institution-id", default="ins_109508")

    sync = subparsers.add_parser("sync")
    sync.add_argument("--item-id")
    sync.add_argument("--days-requested", type=int)

    search = subparsers.add_parser("transactions")
    search.add_argument("--start-date")
    search.add_argument("--end-date")
    search.add_argument("--query")
    search.add_argument("--limit", type=int, default=100)

    summary = subparsers.add_parser("summary")
    summary.add_argument("--start-date")
    summary.add_argument("--end-date")
    summary.add_argument("--group-by", default="category", choices=["category", "merchant", "account"])

    investment_transactions = subparsers.add_parser("investment-transactions")
    investment_transactions.add_argument("--start-date")
    investment_transactions.add_argument("--end-date")
    investment_transactions.add_argument("--limit", type=int, default=100)

    args = parser.parse_args()

    try:
        service = make_service()
        if args.command == "status":
            print_json(service.status())
        elif args.command == "items":
            print_json(service.list_items())
        elif args.command == "accounts":
            print_json(service.list_accounts())
        elif args.command == "liabilities":
            print_json(service.list_liabilities())
        elif args.command == "refresh-liabilities":
            print_json(service.refresh_liabilities())
        elif args.command == "investment-holdings":
            print_json(service.list_investment_holdings())
        elif args.command == "refresh-investment-holdings":
            print_json(service.refresh_investment_holdings())
        elif args.command == "sandbox-create-item":
            print_json(service.create_sandbox_item(args.institution_id))
        elif args.command == "sync":
            print_json(service.sync_transactions(item_id=args.item_id, days_requested=args.days_requested))
        elif args.command == "transactions":
            print_json(
                service.search_transactions(
                    start_date=args.start_date,
                    end_date=args.end_date,
                    query=args.query,
                    limit=args.limit,
                )
            )
        elif args.command == "summary":
            print_json(
                service.spending_summary(
                    start_date=args.start_date,
                    end_date=args.end_date,
                    group_by=args.group_by,
                )
            )
        elif args.command == "investment-transactions":
            print_json(
                service.list_investment_transactions(
                    start_date=args.start_date,
                    end_date=args.end_date,
                    limit=args.limit,
                )
            )
    except PlaidAPIError as exc:
        print_json({"error": exc.safe_dict()})
        raise SystemExit(1)
    except ConfigError as exc:
        print_json({"error": str(exc)})
        raise SystemExit(2)


if __name__ == "__main__":
    main()
