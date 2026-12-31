"""Submit two repeatable synthetic examples to the loopback Order API."""

import argparse

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8100)
    args = parser.parse_args()
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=15
    ) as client:
        for scenario, amount in [("approve", 12500), ("decline", 199)]:
            reply = client.post(
                "/orders",
                headers={"Idempotency-Key": f"phase2-seed-{scenario}"},
                json={"amount_paise": amount, "scenario": scenario},
            )
            if reply.status_code in (502, 503, 504):
                raise SystemExit(
                    f"HTTP {reply.status_code}. Check readiness, then run the seed "
                    "again with the same keys to reconcile."
                )
            if reply.status_code not in (200, 201, 402):
                reply.raise_for_status()
            result = reply.json()
            print(
                reply.status_code,
                result["order_id"],
                result["status"],
                result["payment"]["payment_id"],
            )


if __name__ == "__main__":
    main()
