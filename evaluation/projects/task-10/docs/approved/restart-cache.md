# Restart the cache cluster

This runbook tells the on-call engineer how to restart the cache cluster without an outage. The cluster has three cache nodes: `cache-1`, `cache-2`, and `cache-3`.

## Before you start

- You need the `cache-admin` role and the VPN.
- Please note that the restart should be done between 02:00 and 05:00 UTC, when the traffic is low.
- Do not restart two cache nodes at the same time. The cluster loses data if two cache nodes are down.

## Procedure

The procedure has four steps. Do them for each cache node, one cache node at a time.

1. Utilize `cachectl drain NODE` to drain the cache node.
2. Wait 5 minutes.
3. Restart the cache node with `cachectl restart NODE`.
4. Run `cachectl status NODE`. The cache server is ready when the output shows `state: ready`.

## After the restart

The hit rate, which is displayed on the "Cache overview" dashboard together with the memory usage and the number of evictions for each of the cache nodes in the cluster, is expected to be back above 90 % after approximately 30 minutes, because the cache nodes first need to load the keys that are requested most often by the clients.

Page the platform team in `#cache-ops` if the hit rate stays below 90 %.
