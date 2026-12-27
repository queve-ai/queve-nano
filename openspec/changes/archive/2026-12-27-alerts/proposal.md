# Alerts by email or webhook

## Why

The dashboards show the state of the platform, but only to whoever looks at them. If a service stops, the disk
fills or the certificate expires, the administrator knows it when people complain.

## What Changes

- Five alerts, with the Grafana that is already there: a service that does not answer, the disk, the certificate,
  the requests that fail and the nodes that go away.
- They are sent by email or to a webhook, also of Slack, Teams, Discord or Google Chat. By default, to nobody.
- Two small services that measure what was missing: blackbox_exporter, which asks for the pages through the entry,
  and node_exporter, only for the disk, without the files of the machine.
- `nano_node_paused` is also 1 out of the hours of a node, and while its owner uses it.

Issue: #179. Part of OPS-02.

## Alternatives

- Alertmanager: one more service, for what Grafana already does.
- The alerts of LiteLLM: a gateway that has stopped cannot send them, and they have the messages by default.

## Capabilities

### Modified Capabilities

- `metrics`: the alerts.

## Impact

Some 20 MB of memory more. An upgrade does not send anything until `ALERTS_TO` is written.
