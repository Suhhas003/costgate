"""Rebuild costgate/prices/aws-*.json from AWS's public price files. Needs no AWS account.

python jobs/refresh_prices.py                 # download and rebuild
python jobs/refresh_prices.py --cache DIR     # use <service>-<region>.csv files in DIR
"""

import argparse
import csv
import io
import json
import re
import sys
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path

URL = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/{service}/current/{region}/index.csv"
REGIONS = ("ap-south-1", "us-east-1")
OUT = Path(__file__).resolve().parent.parent / "costgate" / "prices"
EC2 = re.compile(r"^(t3|t3a|t4g|m5|m6i|m6g|m7g|m7i|c5|c6i|c6g|c7g|c7i|r5|r6i|r6g|r7g)\.[a-z0-9]+$")
RDS = re.compile(r"^db\.(t3|t4g|m5|m6i|m6g|m7g|r5|r6i|r6g|r7g)\.[a-z0-9]+$")
ENGINES = {"PostgreSQL": "postgres", "MySQL": "mysql", "MariaDB": "mariadb"}


def rows(service, region, cache):
    if cache:
        stream = open(Path(cache) / f"{service}-{region}.csv", encoding="utf-8", newline="")
    else:
        request = urllib.request.Request(URL.format(service=service, region=region))
        stream = io.TextIOWrapper(urllib.request.urlopen(request, timeout=120), encoding="utf-8", newline="")
    with stream:
        for _ in range(5):  # metadata lines above the header
            stream.readline()
        yield from csv.DictReader(stream)


def ec2(r):
    family, usage = r["Product Family"], r["usageType"]
    if family == "Compute Instance" and EC2.match(r["Instance Type"]) and "metal" not in r["Instance Type"]:
        ok = (
            r["Tenancy"] == "Shared"
            and r["Operating System"] == "Linux"
            and r["Pre Installed S/W"] == "NA"
            and r["CapacityStatus"] == "Used"
            and r["operation"] == "RunInstances"
            and r["Unit"] == "Hrs"
        )
        return f"ec2:{r['Instance Type']}" if ok else None
    if family == "Storage" and r["Volume API Name"] in ("gp2", "gp3", "st1", "sc1", "standard"):
        return f"ebs:{r['Volume API Name']}" if r["Unit"] == "GB-Mo" and "MULTI_AZ" not in usage else None
    if family == "NAT Gateway":
        if re.search(r"(^|-)NatGateway-Hours$", usage):
            return "nat:hour"
        if re.search(r"(^|-)NatGateway-Bytes$", usage):
            return "nat:gb"
    return None


def rds(r):
    zone = {"Single-AZ": "single", "Multi-AZ": "multi"}.get(r["Deployment Option"])
    if not zone:
        return None
    engine = ENGINES.get(r["Database Engine"])
    if r["Product Family"] == "Database Instance" and engine and RDS.match(r["Instance Type"]):
        ok = r["Unit"] == "Hrs" and "ExtendedSupport" not in r["usageType"] and "Optimized" not in r["usageType"]
        return f"rds:{engine}:{r['Instance Type']}:{zone}" if ok else None
    if r["Product Family"] == "Database Storage":
        disk = re.search(r"(^|[:-])(GP2|GP3)-Storage$", r["usageType"])
        if disk:
            return f"rds-storage:{disk.group(2).lower()}:{zone}"
    return None


def elb(r):
    kind = {"Load Balancer-Application": "alb", "Load Balancer-Network": "nlb"}.get(r["Product Family"])
    if r["Location Type"] != "AWS Region" or re.search(r"(^|-)TS-", r["usageType"]):  # trust stores
        return None
    if kind and re.search(r"(^|-)LoadBalancerUsage$", r["usageType"]):
        return f"{kind}:hour"
    if kind and re.search(r"(^|-)LCUUsage$", r["usageType"]):
        return f"{kind}:lcu"
    return None


def transfer(r):
    out = re.fullmatch(r"([A-Z0-9]+-)?DataTransfer-Out-Bytes", r["usageType"])
    return "egress:gb" if out and r["Unit"] == "GB" else None


SERVICES = {"AmazonEC2": ec2, "AmazonRDS": rds, "AWSELB": elb, "AWSDataTransfer": transfer}
REQUIRED = (
    "ec2:t3.medium", "ec2:t4g.small", "ebs:gp3", "ebs:gp2", "nat:hour", "nat:gb", "rds:postgres:db.t4g.medium:single",
    "rds:mysql:db.t4g.medium:multi", "rds-storage:gp3:single", "rds-storage:gp2:multi", "alb:hour", "alb:lcu",
    "nlb:hour", "nlb:lcu", "egress:gb",
)  # fmt: skip


def build(region, cache):
    found = {}
    for service, key_of in SERVICES.items():
        for r in rows(service, region, cache):
            if r["TermType"] != "OnDemand" or r["Currency"] != "USD":
                continue
            key = key_of(r)
            usd = Decimal(r["PricePerUnit"])
            # The first paid tier is the highest price, so later tiers are ignored.
            if key and usd > 0 and (r["StartingRange"] or "0") == "0":
                found.setdefault(key, set()).add(usd)
    clashes = {k: sorted(v) for k, v in found.items() if len(v) > 1}
    missing = [k for k in REQUIRED if k not in found]
    if clashes or missing:
        sys.exit(f"{region}: AWS changed its price files.\n  clashing: {clashes}\n  missing: {missing}")
    return {k: f"{min(found[k]).normalize():f}" for k in sorted(found)}


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--cache")
    args.add_argument("--region", choices=REGIONS, help="only this region")
    options = args.parse_args()
    cache = options.cache
    for region in [options.region] if options.region else REGIONS:
        prices = build(region, cache)
        doc = {
            "schema": 1,
            "kind": "aws",
            "region": region,
            "checked_date": date.today().isoformat(),
            "sources": [URL.format(service=s, region=region) for s in SERVICES],
            "prices": prices,
        }
        (OUT / f"aws-{region}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{region}: {len(prices)} prices")


if __name__ == "__main__":
    main()
