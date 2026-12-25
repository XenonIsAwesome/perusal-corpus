# Operator guide

Lanternfish reads carrier events and answers "where is my parcel?".

## Running it

1. Start the ingest service.
2. Start the gateway.
3. Open the tracking page.
4. Watch the logs for one hour.

The ingest service polls each carrier every **two minutes**. A carrier that
fails three times in a row is paused.

## Carriers

| Carrier | Region | Format |
| --- | --- | --- |
| Gullway | North | JSON |
| Kestrel Post | South | CSV |
| Far Skerry | Islands | JSON |

## Alerts

An alert fires when a parcel is *stuck*.

## Retention

Events are kept for 180 days. Delivered parcels are archived after 14 days.

```sh
./tools/deploy.sh staging
./tools/deploy.sh production --confirm
```
