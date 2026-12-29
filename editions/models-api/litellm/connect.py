"""Use the models of another platform: `./queve-nano connect` runs it next to the gateway."""

import argparse
import getpass
import hashlib
import json
import math
import os
import sys
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

OPENAI, OWN = "/api/openai/v1", "/api/queve/v1"
# How LiteLLM calls each price of the catalogue, for the unit and what it is for.
PRICES = {
    ("input", "token"): "input_cost_per_token",
    ("cached_input", "token"): "cache_read_input_token_cost",
    ("output", "token"): "output_cost_per_token",
    ("output", "image"): "output_cost_per_image",
    ("input", "character"): "input_cost_per_character",
    ("input", "second"): "input_cost_per_second",
    ("output", "second"): "output_cost_per_second",
}
# Without a price they are free, and not at the one that LiteLLM knows for that name.
BY_TOKEN = ("input_cost_per_token", "output_cost_per_token")
TOKENS = {None, "chat", "embedding", "rerank", "classification"}
# The gateway sends them their own fields. The others are normal requests there: nobody gives way.
OWN_FIELDS = {"rerank", "classification", "speech", "music", "image"}
LONGEST = 1000
NOTICE = """\
The other platform receives what your users write to these models, and everything is paid by your
key of it. The projects with sensitive data cannot use them."""
Row = dict[str, Any]


class ProblemError(Exception):
    """What the administrator reads."""


def address(text: str) -> str:
    text = text if "://" in text else f"https://{text}"
    parts = urlsplit(text)
    if parts.scheme not in {"https", "http"} or not parts.hostname or "@" in parts.netloc:
        raise argparse.ArgumentTypeError("write it as https://ai.example.org")
    return f"{parts.scheme}://{parts.netloc.lower()}"


def clean(text: Any) -> str:
    """The other platform has written it, and it is shown in a terminal."""
    return "".join(letter for letter in str(text or "") if letter.isprintable())[:LONGEST]


def deployment(model: Row, name: str, where: str) -> Row:
    """What LiteLLM needs to know of a model, from what the other platform says."""
    kind = model.get("type")
    prices = {}
    for price in model.get("pricing") or ():
        cost = price["credits"] / price["per"]
        # Nobody has to earn credits with a request.
        if not (math.isfinite(cost) and cost >= 0):
            raise ProblemError(f"The price of {clean(model['id'])} is not valid.")
        field = PRICES.get((price["for"], price["unit"]))
        if field:
            prices[field] = cost
    if kind in TOKENS:
        prices = dict.fromkeys(BY_TOKEN, 0) | prices
    path = OWN if kind == "rerank" else OPENAI
    inputs = (model.get("architecture") or {}).get("input_modalities")
    about = {
        "type": kind,
        "description": clean(model.get("description")) or None,
        "max_input_tokens": model.get("context_length"),
        "supports_vision": "image" in inputs if inputs and kind in {None, "chat"} else None,
        "supports_reasoning": model.get("reasoning"),
        "supports_function_calling": model.get("tools"),
    }
    provider = "hosted_vllm" if kind in OWN_FIELDS else "openai"
    return {
        "litellm_params": {
            "model": f"{provider}/{model['id']}",
            "api_base": where + path,
            "litellm_credential_name": name,
            **prices,
        },
        "model_info": {
            **{field: value for field, value in about.items() if value is not None},
            "connection": name,
        },
    }


def mark(wanted: Row) -> str:
    """To know if it has changed: LiteLLM adds fields of its own to what it answers."""
    return hashlib.sha256(json.dumps(wanted, sort_keys=True).encode()).hexdigest()


class Platform:
    def __init__(self) -> None:
        headers = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
        self.client = httpx.Client(base_url="http://127.0.0.1:4000", headers=headers, timeout=90)

    def ask(self, method: str, path: str, body: Row | None = None) -> Any:
        return self.client.request(method, path, json=body).raise_for_status().json()

    def models(self) -> list[Row]:
        found: list[Row] = self.ask("GET", "/model/info")["data"]
        return found

    def connections(self) -> dict[str, Row]:
        return {
            item["credential_name"]: item["credential_info"]
            for item in self.ask("GET", "/credentials")["credentials"]
            if (item["credential_info"] or {}).get("connection")
        }

    def look(self, name: str, where: str, key: str = "") -> Row:
        body = {"name": name, "address": where, "key": key}
        found: Row = self.ask("POST", "/api/v1/connections", body)
        if "problem" in found:
            raise ProblemError(clean(found["problem"]))
        return found

    def remove(self, models: list[Row]) -> None:
        for item in models:
            self.ask("POST", "/model/delete", {"id": item["model_info"]["id"]})


def left(key: Row) -> str:
    if key.get("limit") is None:
        return "without a limit of credits"
    until = f", until {clean(key['limit_reset'])[:10]}" if key.get("limit_reset") else ""
    return f"{key['limit_remaining']:.2f} of {key['limit']:g} credits left{until}"


def say(what: str, names: list[str]) -> None:
    if names:
        print(f"{what}: {', '.join(sorted(names))}")


def connect(platform: Platform, args: argparse.Namespace) -> None:
    name = urlsplit(args.address).netloc
    known = platform.connections().get(name)
    print(NOTICE)
    if args.address.startswith("http://"):
        print(
            "Without https://, whoever is in the network between both can read it all, and the key."
        )
    ask = f"Key of {args.address}" + (" (press Enter to use the one of before)" if known else "")
    key = (getpass.getpass(f"{ask}: ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
    if not key and not known:
        raise ProblemError("It needs a key of a project of the other platform.")
    kept = known or {}
    prefix = kept.get("prefix", "") if args.prefix is None else args.prefix
    only = kept.get("only", []) if args.model is None else args.model
    only = [] if only == ["all"] else only

    there = platform.look(name, args.address, key)
    offered = {model["id"]: model for model in there["models"] if model["id"].isprintable()}
    if missing := [model for model in only if model not in offered]:
        raise ProblemError(
            f"The key cannot use {', '.join(missing)}. It can use: {', '.join(offered)}"
        )
    chosen = {model: offered[model] for model in only or offered}
    batches = [model for model in chosen if chosen[model].get("only_batches")]
    wanted = {
        prefix + model: deployment(about, name, args.address)
        for model, about in chosen.items()
        if model not in batches
    }
    here = platform.models()
    before = [item for item in here if item["model_info"].get("connection") == name]
    others = {item["model_name"] for item in here if item not in before} | {*there["aliases"]}
    taken = [model for model in wanted if model in others]
    wanted = {model: about for model, about in wanted.items() if model not in taken}

    if key or not known or kept != {"connection": args.address, "prefix": prefix, "only": only}:
        body = {
            "credential_name": name,
            "credential_values": {"api_key": key} if key else {},
            "credential_info": {"connection": args.address, "prefix": prefix, "only": only},
        }
        path = f"/credentials/{quote(name, safe='')}" if known else "/credentials"
        platform.ask("PATCH" if known else "POST", path, body)

    same = {
        item["model_name"]
        for item in before
        if item["model_name"] in wanted
        and item["model_info"].get("connection_mark") == mark(wanted[item["model_name"]])
    }
    for model, about in wanted.items():
        if model not in same:
            info = {**about["model_info"], "connection_mark": mark(about)}
            platform.ask("POST", "/model/new", {**about, "model_name": model, "model_info": info})
    # After adding the new one, so that a model that changes is always there.
    platform.remove([item for item in before if item["model_name"] not in same])

    names = {item["model_name"] for item in before}
    say("Added", [model for model in wanted if model not in names])
    say("Changed", [model for model in wanted if model in names - same])
    say("Removed", [model for model in names if model not in wanted])
    say("The same as before", [*same])
    say("Not added, because they can only be used in batches", batches)
    say("Not added, because that name already exists here", taken)
    if taken:
        print("To add them, put something before the names, such as: --prefix other-")
    print(f"Your key: {left(there['key'])}.")


def status(platform: Platform, _: argparse.Namespace) -> None:
    connections, here = platform.connections(), platform.models()
    if not connections:
        print("It is not connected to any other platform.")
    for name, about in connections.items():
        print(about["connection"])
        try:
            print(f"  Your key: {left(platform.look(name, about['connection'])['key'])}")
        except ProblemError as problem:
            print(f"  {problem}")
        models = [item for item in here if item["model_info"].get("connection") == name]
        say("  Models", [item["model_name"] for item in models])


def disconnect(platform: Platform, args: argparse.Namespace) -> None:
    name = urlsplit(args.address).netloc
    if name not in platform.connections():
        raise ProblemError(f"It is not connected to {args.address}.")
    models = [item for item in platform.models() if item["model_info"].get("connection") == name]
    platform.remove(models)
    platform.ask("DELETE", f"/credentials/{quote(name, safe='')}")
    say("Removed", [item["model_name"] for item in models])
    print(f"Disconnected from {args.address}. Its key is no longer here.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="./queve-nano")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser(
        "connect",
        help="use the models of another queve-nano",
        description="Use the models of another queve-nano, with a key of it. Repeat it to update "
        "them. `connect status` says what is connected.",
    )
    add.add_argument("address", type=address, help="such as https://ai.example.org")
    add.add_argument("--model", action="append", help="only this one; repeat it for more, or all")
    add.add_argument("--prefix", help="what goes before their names here, such as other-")
    commands.add_parser("status", help="the connections, and what is left to each key")
    commands.add_parser("disconnect", help="remove its models").add_argument(
        "address", type=address
    )
    args = parser.parse_args()
    try:
        {"connect": connect, "status": status, "disconnect": disconnect}[args.command](
            Platform(), args
        )
    except ProblemError as problem:
        sys.exit(f"queve-nano: {problem}")
    except httpx.HTTPStatusError as problem:
        sys.exit(f"queve-nano: the gateway answers {problem.response.status_code}: "
                 f"{clean(problem.response.text)}")  # fmt: skip
    except httpx.HTTPError as problem:
        sys.exit(f"queve-nano: the gateway does not answer: {problem}")


if __name__ == "__main__":
    main()
