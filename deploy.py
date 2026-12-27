"""Deploys Axle to AWS: the API first, then the site.

    pip install boto3 aws-sam-cli
    python deploy.py            deploy
    python deploy.py --check    build everything and check credentials, change nothing

Uses the normal AWS credential chain (environment, ~/.aws, SSO) and backend/.env.
AI stays off unless backend/.env sets AXLE_AI.
"""

import mimetypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
STACK, REGION, TABLE = "carscout", "us-east-1", "carscout-listings-cache"
SITE = "d1j3m9qdbgs5ik.cloudfront.net"


def run(*command, cwd=ROOT, env=None):
    executable = shutil.which(command[0]) or sys.exit(f"{command[0]} is not installed.")
    subprocess.run([executable, *command[1:]], cwd=cwd, env={**os.environ, **(env or {})}, check=True)


def settings() -> dict:
    path = ROOT / "backend" / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    return {key.strip(): value.strip().strip("\"'") for key, value in pairs}


def package_api():
    """Lambda's copy of the backend, with dependencies built for its processor."""
    target = ROOT / "build_pkg"
    shutil.rmtree(target, ignore_errors=True)
    # uvicorn is only for running locally, and Lambda already has boto3.
    wanted = [line.split("#")[0].strip() for line in (ROOT / "backend/requirements.txt").read_text(encoding="utf-8").splitlines()]
    wanted = [name for name in wanted if name and not name.startswith(("uvicorn", "boto3"))]
    run(sys.executable, "-m", "pip", "install", "-q", *wanted, "--target", str(target), "--platform",
        "manylinux2014_aarch64", "--implementation", "cp", "--python-version", "3.12", "--only-binary=:all:")
    for source in (ROOT / "backend").glob("*.py"):
        if not source.name.startswith(("test_", "create_")):
            shutil.copy(source, target)
    (target / "data").mkdir()
    for name in ("carData.json", "dealers.json", "zip_centroids.csv"):
        shutil.copy(ROOT / "data" / name, target / "data")


def build_site(api_url: str):
    run("npm", "ci", "--silent", cwd=ROOT / "frontend")
    run("npm", "run", "build", cwd=ROOT / "frontend", env={"VITE_API_BASE": api_url})


def upload_site(session, account: str):
    s3, cloudfront = session.client("s3"), session.client("cloudfront")
    dist, bucket = ROOT / "frontend" / "dist", f"carscout-web-{account}"
    files = sorted((p for p in dist.rglob("*") if p.is_file()), key=lambda p: p.name == "index.html")
    for path in files:          # index.html last, so it never points at files not there yet
        key = path.relative_to(dist).as_posix()
        kind = mimetypes.guess_type(key)[0] or "application/octet-stream"
        keep = "public, max-age=31536000, immutable" if key.startswith("assets/") else "no-cache"
        s3.upload_file(str(path), bucket, key, ExtraArgs={"ContentType": kind, "CacheControl": keep})
    print(f"uploaded {len(files)} files to {bucket}")
    for page in cloudfront.get_paginator("list_distributions").paginate():
        for item in page["DistributionList"].get("Items", []):
            if item["DomainName"] == SITE:
                cloudfront.create_invalidation(DistributionId=item["Id"], InvalidationBatch={
                    "Paths": {"Quantity": 1, "Items": ["/*"]}, "CallerReference": str(time.time())})
                print("cleared the CloudFront cache")


def main():
    import boto3

    check = "--check" in sys.argv
    package_api()
    session, account = boto3.Session(region_name=REGION), None
    try:
        account = session.client("sts").get_caller_identity()["Account"]
    except Exception as exc:  # noqa: BLE001
        if not check:
            sys.exit(f"No working AWS credentials ({type(exc).__name__}). Sign in to AWS, then run this again.")
    if check:
        build_site("https://example.invalid")
        print(f"\nBuilds are fine. AWS credentials: {'found' if account else 'NOT found'}. Nothing was deployed.")
        return

    env = settings()
    run(sys.executable, "backend/create_cache_table.py", env={"CARSCOUT_DYNAMO_TABLE": TABLE, "AWS_REGION": REGION})
    values = {"AutodevApiKey": env.get("AUTODEV_API_KEY"), "OpenRouterApiKey": env.get("OPENROUTER_API_KEY"),
              "AxleAi": env.get("AXLE_AI") or "off", "AllowedOrigins": f"https://{SITE}"}
    run("sam", "deploy", "--stack-name", STACK, "--region", REGION, "--resolve-s3", "--capabilities", "CAPABILITY_IAM",
        "--no-confirm-changeset", "--no-fail-on-empty-changeset",
        "--parameter-overrides", *[f"{key}={value}" for key, value in values.items() if value])
    outputs = session.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]
    build_site(next(o["OutputValue"] for o in outputs if o["OutputKey"] == "ApiUrl"))
    upload_site(session, account)
    print(f"\nLive: https://{SITE}")


if __name__ == "__main__":
    main()
