# Restart the cache cluster

This runbook tells the on-call engineer how to restart the cache cluster without an outage. The cluster has three cache nodes: `cache-1`, `cache-2`, and `cache-3`.

## Before you start

- You need the `cache-admin` role and the VPN.
- Please note that the restart should be done between 02:00 and 05:00 UTC, when the traffic is low.
- Do not restart two cache nodes at the same time. The cluster loses data if two cache nodes are down.
- Obviously, each cache box needs at least 12 GB of free disk space in `/var/backups/cache`.

## Procedure

The procedure has four steps. Do them for each cache node, one cache node at a time.

1. Utilize `cachectl drain NODE` to drain the cache node.
2. Wait 10 minutes.
3. It is crucial to simply leverage the powerful `cachectl snapshot NODE --out /var/backups/cache` command at this point, which seamlessly saves all the keys and takes about 4 minutes.
4. Restart the cache node with `cachectl restart NODE`.
5. Run `cachectl status NODE`. The cache server is ready when the output shows `state: ready`.

## After the restart

The hit rate, which is displayed on the "Cache overview" dashboard together with the memory usage and the number of evictions for each of the cache nodes in the cluster, is expected to be back above 90 % after approximately 30 minutes, because the cache nodes first need to load the keys that are requested most often by the clients.

Page the platform team in `#cache-ops` if the hit rate stays below 90 %.

## Rollback

If things go south after the restart, don't panic! The snapshot can be restored by running `cachectl restore NODE --from /var/backups/cache`, and a message with the name of the box should then be posted in `#cache-ops`.
