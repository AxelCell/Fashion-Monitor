#!/usr/bin/env python3
"""
WAT Tool: Add Subscriber
=========================
Adds a new subscriber to the fashion report mailing list.
Sends a welcome email automatically.

Usage:
  python tools/add_subscriber.py your@email.com
  python tools/add_subscriber.py your@email.com --name "Jane" --skin-type fair_cool --gender womenswear
  python tools/add_subscriber.py --list         (list all active subscribers)
  python tools/add_subscriber.py --unsubscribe your@email.com
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import init_db, get_session


def main() -> None:
    parser = argparse.ArgumentParser(description="Fashion Report - Subscriber Manager")
    parser.add_argument("email", nargs="?", help="Email address to add")
    parser.add_argument("--name", default="", help="Subscriber name")
    parser.add_argument("--skin-type", default="", dest="skin_type",
                        choices=["fair_cool", "fair_warm", "medium_cool", "medium_warm",
                                 "medium_olive", "deep_cool", "deep_warm", "deep_neutral", ""],
                        help="Skin type for personalized color guide")
    parser.add_argument("--gender", default="unisex", dest="gender_pref",
                        choices=["womenswear", "menswear", "unisex"],
                        help="Gender preference for trend filtering")
    parser.add_argument("--list", action="store_true", help="List all active subscribers")
    parser.add_argument("--unsubscribe", metavar="EMAIL", help="Unsubscribe an email address")
    parser.add_argument("--no-welcome", action="store_true", help="Skip welcome email")

    args = parser.parse_args()

    init_db()

    with get_session() as session:
        from email_system.subscriber_manager import (
            add_subscriber, unsubscribe_by_email,
            list_subscribers, get_subscriber_count,
        )

        if args.list:
            subs = list_subscribers(session, active_only=True)
            counts = get_subscriber_count(session)
            print(f"\nActive subscribers: {counts['active']} / {counts['total']} total\n")
            print(f"{'Email':<35} {'Name':<20} {'Skin Type':<15} {'Gender'}")
            print("-" * 85)
            for s in subs:
                print(f"{s.email:<35} {(s.name or ''):<20} {(s.skin_type or 'not set'):<15} {s.gender_pref or 'unisex'}")
            print()
            return

        if args.unsubscribe:
            ok = unsubscribe_by_email(args.unsubscribe, session)
            if ok:
                print(f"Unsubscribed: {args.unsubscribe}")
            else:
                print(f"Email not found: {args.unsubscribe}")
                sys.exit(1)
            return

        if not args.email:
            parser.print_help()
            sys.exit(1)

        sub = add_subscriber(
            email=args.email,
            name=args.name,
            gender_pref=args.gender_pref,
            skin_type=args.skin_type,
            session=session,
            send_welcome=not args.no_welcome,
        )

        if sub:
            print(f"\nSubscriber added:")
            print(f"  Email     : {sub.email}")
            print(f"  Name      : {sub.name or '(not set)'}")
            print(f"  Skin type : {sub.skin_type or '(not set)'}")
            print(f"  Gender    : {sub.gender_pref or 'unisex'}")
            print(f"  Token     : {sub.unsubscribe_token}")
            print()
        else:
            print("Failed to add subscriber (already exists or invalid email)")
            sys.exit(1)


if __name__ == "__main__":
    main()
