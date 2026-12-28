# The administrators can use the console of Keycloak

## Why

The console of Keycloak stayed blank in every deployment. It only listens on the machine itself, but to sign in it went to the public address, where the
realm of the administrators is blocked on purpose. So nobody could create, disable or give a role to a user there, as the guide says. The tests
only used the API. It was seen when taking the images of the guide.

## What Changes

The realm of the administrators has its own address, the one of the console.

Discarded: opening that realm in the public address. It would let anybody try passwords of the administrators.

## Impact

The edition *Web admin*. An installation that exists is repaired when it is upgraded.
