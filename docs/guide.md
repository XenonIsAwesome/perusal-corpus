# Operator guide

Lanternfish reads carrier events and answers "where is my parcel?".

## Running it

1. Start the ingest service.
2. Start the gateway.
3. Open the tracking page.

The ingest service polls each carrier every **five minutes**. A carrier that
fails three times in a row is paused.

## Carriers

| Carrier | Region | Format |
| --- | --- | --- |
| Gullway | North | JSON |
| Kestrel Post | South | CSV |
| Old Harbour | Islands | XML |

## Retention

Events are kept for 90 days. Delivered parcels are archived after 14 days.

```sh
./tools/deploy.sh staging
./tools/deploy.sh production
```

Carriers do not scan on public holidays.
