# Examples

Complete before-and-after examples. Each example lists the rules that the rewrite applies. The incorrect texts are between `ctw-ignore` markers so that the linter does not report them.

## 1. README introduction

Not:

<!-- ctw-ignore-start -->
> 🚀 **Welcome to FastQueue!** In today's fast-paced world, developers need a robust, scalable, and seamless way to handle background jobs. FastQueue is not just another job queue — it's a powerful platform that empowers teams to unlock the full potential of asynchronous processing. Let's dive in!
<!-- ctw-ignore-end -->

Write:

> # FastQueue
>
> FastQueue runs background jobs for Python applications. It stores jobs in Redis and retries failed jobs automatically.

Rules: SLP-01, SLP-02, SLP-06, SLP-08, SLP-09, SLP-11, SLP-13, SLP-14, SLP-19, PAR-04.

## 2. Procedure

Not:

<!-- ctw-ignore-start -->
> To upgrade, you should first make sure you've backed up your data, then simply run the upgrade script which will automatically migrate the database and restart all of the services, although this might take a while depending on the size of your database.
<!-- ctw-ignore-end -->

Write:

> **Upgrade to version 4**
>
> CAUTION: The upgrade stops all services. Plan a maintenance window.
>
> 1. Back up the database:
>
>    ```
>    fq backup --all
>    ```
>
> 2. Run the upgrade script. The script migrates the database and restarts the services.
>
>    ```
>    ./upgrade.sh 4.0
>    ```
>
> 3. Make sure that all services are active:
>
>    ```
>    fq status
>    ```
>
> Note: The migration takes approximately 1 minute for each 10 GB of data.

Rules: PRO-01, PRO-03, PRO-04, PRO-05, PRO-07, SAF-01, SAF-04, SEN-01, SEN-02, GRM-01, GRM-08, SEN-05, SLP-03, SLP-05.

## 3. Description

Not:

<!-- ctw-ignore-start -->
> The authentication module, which plays a crucial role in the overall security posture of the system, leverages industry-standard JWT tokens that are issued by the identity provider and subsequently validated by the gateway, thereby ensuring that only authorized users are able to access protected resources.
<!-- ctw-ignore-end -->

Write:

> The gateway accepts only requests that have a valid JSON Web Token (JWT). The identity provider issues the tokens. For each request, the gateway validates the signature and the expiry time of the token. If the token is not valid, the gateway returns status 401.

Rules: SEN-01, SEN-03, GRM-04, GRM-05, VOC-01, VOC-10, SEN-06, SLP-02, SLP-06, SLP-10, PAR-01.

## 4. Release notes

Not:

<!-- ctw-ignore-start -->
> We're thrilled to announce v2.5! This release brings a ton of exciting improvements, including blazing-fast exports, a revamped settings page, and various bug fixes. As always, we've worked hard to make your experience even better!
<!-- ctw-ignore-end -->

Write:

> **Version 2.5.0, 2026-11-20**
>
> New features:
>
> - The CSV export is now 4 times faster for files of more than 100 MB.
> - The settings page has a search field.
>
> Fixed problems:
>
> - The dashboard showed the wrong time zone for users in UTC+13. The dashboard now uses the time zone of the user profile.
> - The import stopped on empty lines. The import now skips empty lines.

Rules: SLP-01, SLP-03, SLP-05, SLP-11, SLP-15, SEN-05, SEN-06, GRM-01, LST-01, LST-03. The number "4 times" is correct only if the release team measured it. If not, delete it.

## 5. Incident summary

Not:

<!-- ctw-ignore-start -->
> On Tuesday afternoon, things started to go sideways when our payment service began experiencing intermittent failures. After a long and painful investigation, the team eventually discovered that a misconfigured connection pool was the culprit. Thankfully, the issue was resolved fairly quickly and only a small number of customers were impacted.
<!-- ctw-ignore-end -->

Write:

> On 2026-11-17, from 14:02 to 14:49 UTC, 3% of card payments failed. The orders of 412 customers failed. The direct cause was the connection pool of the payment service: its maximum size was 10 instead of 100 after the deployment at 13:55 UTC.[^1] The team restored the correct value at 14:45 UTC.
>
> [^1]: Deployment record DEP-2231, configuration diff.

Rules: SLP-03, SLP-04, SLP-05, SLP-13, SEN-06, VOC-02, VOC-08, VOC-14, VOC-15, REF-01, PAR-04.

## 6. Status update

Not:

<!-- ctw-ignore-start -->
> Overall, the project is progressing well and we're making great strides toward our goals. There are a few minor risks that we're keeping an eye on, but nothing too concerning at this point in time. Moving forward, the team will continue to focus on delivering value.
<!-- ctw-ignore-end -->

Write:

> **Status:** At risk. The data migration is 2 weeks late because the source system has 3 times more records than planned.
>
> | Risk | Effect | Action | Owner |
> |---|---|---|---|
> | Migration is late | Launch moves from 1 March to 15 March | Add a second migration worker | Data team lead |
>
> **Decision necessary by 2026-12-01:** Launch on 15 March, or launch on 1 March without historical data.

Rules: SLP-03, SLP-04, SLP-05, SLP-06, SLP-15, VOC-08, SEN-06, PAR-04.

## 7. Specification mode

Not:

<!-- ctw-ignore-start -->
> Clients should retry failed requests, and the server may return a Retry-After header which clients should respect.
<!-- ctw-ignore-end -->

Write (correct in specification mode, so the standard-mode linter must not check it):

<!-- ctw-ignore-start -->
> The keywords MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY have the meanings of RFC 2119 and RFC 8174. They have these meanings only in uppercase.
>
> - A client SHOULD retry a request that fails with status 503.
> - The server MAY return a `Retry-After` header with status 503.
> - If the response has a `Retry-After` header, the client MUST NOT retry before the time in the header.
<!-- ctw-ignore-end -->

Rules: TXT-03, SEN-02, LST-01, PRO-06.

## 8. Process proposal

Not:

<!-- ctw-ignore-start -->
> So, I've been thinking a lot about how we all share the test environment, and honestly it's a bit of a mess right now. Hopefully this new process will make things way more transparent and seamless for everyone! Basically, all reservations should go through the calendar, then somebody will check them, and we'll clean up at some point after the tests, etc. Let me know what you think!
<!-- ctw-ignore-end -->

Write:

> **Process for reservations of the test environment**
>
> Please review this process by 27 November and add your comments to the ticket.
>
> At the moment, each team deploys to the test environment without a reservation, and one team can overwrite the version of another team. I propose that we reserve the environment in one calendar and remove the test data after each test. Then each team can see when the environment is free, and each test starts from a known state.
>
> The process has these steps:
>
> 1. The tester creates a reservation in the calendar, not in the chat.
> 2. The tester adds the version, the goal of the test, and the duration. The maximum duration is 2 days.
> 3. The owner of the environment compares the reservation with the other reservations of the week.
> 4. The owner accepts the reservation or proposes a different day.
> 5. The tester deploys the version and does the test.
> 6. The tester removes the test data on the last day of the reservation. Example: for a reservation from Monday to Tuesday, the tester removes the data on Tuesday.
> 7. The owner runs the health check and closes the reservation.
>
> The diagram shows the statuses of a reservation in the calendar:
>
> ```mermaid
> flowchart TD
>     A[Requested] --> B[Compared] --> C[Accepted] --> D[Version deployed]
>     D --> E[In test] --> F[Data removed] --> G[Health check] --> H[Closed]
> ```

Rules: AID-08, AID-09, AID-10, SLP-01, SLP-03, SLP-04, SLP-11, SLP-16, VOC-13, SEN-05, LST-01.
