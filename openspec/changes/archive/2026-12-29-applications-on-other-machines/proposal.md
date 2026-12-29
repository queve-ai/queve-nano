# Applications on other machines, and people who accept them

## Why

- An application had to run on the machine of the platform, because the addresses where it asks for the keys of its users were only in the internal network. Most applications of an organization are somewhere else.
- People did not know that an application was going to spend from their budget, unless it told them.

## What Changes

- The public entry has `/applications/*`. `application add --from` says from which addresses, or `any`. The entry writes the address of who asks, and replaces what comes with the request.
- A brake to wrong credentials, by address, and `application secret` to change one.
- Applications are trusted or not. If not, each person accepts it the first time, in a page of Keycloak with our texts. The ones that already exist are trusted.

## Discarded

- **Open to any address by default**: a stolen secret would work from anywhere. It is not enough to spend, which also needs a person who has just signed in, but it says if somebody that it knows is still active.
- **A certificate for each application**: safer, and much more work for who administers and who develops.
- **A page of our own to accept**: Keycloak already has it, remembers it, and does not give anything until it is accepted.
- **A brake by application**: anybody could stop the application of somebody else.

## Impact

Two columns in the table of the applications. The sign-in of the platform is also in Spanish, for who has the browser in Spanish.
