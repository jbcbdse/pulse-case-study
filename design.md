# Pulse Feed Design

## Current state and key objective / problem statement

SignalBoard is a community platform where users discuss emerging technologies in the format of a 2010s anonymized social media website, like Digg, Slashdot, or Reddit with a focus on emerging technologies.

It has 10,000 active users and is steadily growing at a pace toward 100,000 in the next 24 months.

Users create posts in an uncategorized stream, like Twitter. Users today may see posts today purely chronologically or based on some light personalization algorithm.

Our goal is to develop a Pulse Feed feature that helps users stay informed of trends, even outside the user's personal preferences. The goal is not for this feature to be personalized, but instead exhibit the current trends across the community, similar to a "Trending" list on Twitter that is not personalized.

SignalBoard posts have comments, but does not have upvotes/downvotes/likes. Post engagement is currently measured by comments.

For this exercise we will assume English and that internationalization is not in scope. A real-world 

## Data model & trend computation

To determine trends we need to capture some metrics for each post:

- Capture topics and topic relevance for each post. Example: hardware (60%), CPU architecture (90%), AI (40%)
- Views and view time - how many times has a post been viewed and what's the average time spent viewing a post. Is this increasing?
- Information density. Measure facts-per-word. Posts that are walls of text with little substance will score low. Posts with a paragraph full of facts will score high.
- Number of comments over time, recent comments scoring higher
- Comment sentiment analysis
- Post intent - is the post a question, informational, discussion, anectdotal
- Post tone - Ignore obscene posts or low quality writing, boost well-written posts of appropriate size

### Data structure

```
Post
====
id: PK
user: FK
title: string
content: string
timestamp: Date

PostAnalysis
============
post: FK
fact_density: number # percentage score
intent: enum
vector: number[]
authorship_quality: number #

PostAnalysisTopic
=================
post: FK
topic: FK
relevance: number 

PostViews
=========
post: FK
hour: Date
view_count: number
average_view_time: number

PostComment
===========
id: PK
post: FK
user: FK
timestamp: Date
content: string

PostCommentAnalysis
===================
comment: FK
sentiment: number # -100% thru 100%, 0 is neutral

Topic
=====
id: PK
name: string (unique)
parent: FK
vector: number[] # accounts for all hierarchy

TopicTrend
==========
id: PK
date: Date
topic: FK
rank: number

TopcTrendPost
=============
topic_trend: FK
post: FK
rank: number
```

The above is normalized, but Post documents may include all the data in a single MongoDB document if MongoDB is chosen.

## Application design

### Post analysis

Some analysis can be done when a post is first written. Some analysis can only be done after a post has garnered some engagement.

When a post is written, an event is emitted to an event stream. Separate observers of this stream will analyze each post:

- An AI agent will analyze for topic and topic relevance
  - For each topic, check if it is in the database
  - If not, search for a duplicate topic by vector
  - If not a precise match, add it and identify the appropriate parent topic if any
- An AI agent will measure for post size and density scoring a %
- An AI agent will measure post intent and categorize the post under an enumerated list of intents:
  - informational: news, article
  - anecdotal: personal stories
  - discussion: intended to spur discussion
  - question: looking for advice or asking for facts
  - instructional: how to guides, code examples
  - misc: none of the above
- An AI agent will measure authorship quality (grammar, obscenity)
- Add the post to a vector store

As a comment is added to a post, an event is emitted to an event string. An observer of this stream will analyze each comment:

- An AI agent will analyze the comment for sentiment (0 = neutral)

As users browse the app/site, collect view data through client-size telemetry:

- What post is viewed
- How long is the post on the screen

On a nightly cron schedule, let's say 3am ET, run a job that that aggregates analysis to build the data required for trends:

- Identify top 10 topics
- Perform another duplicate check of the identified topics
  - Search the Topic collection for duplicate topics
  - If a duplicate topic is found, combine the duplicate topic with the original target topic
- Identify the top 10 posts under each topic based on:
  - relevance
  - comment count
  - comment trend - gaining more comments over time
  - comment sentiment - ignore posts with majority negative sentiment
- Feed this information to an AI agent that can generate a post highlighting the top 5 trends for today. This post will be generated in prose format, intended to engage users reading content, not just a list in a sidebar.

```sql
-- Nightly trend build (Step 2): top 10 topics by weighted engagement + quality.
-- Weights: quality 20%, comment volume 15%, comment frequency 15%,
--          comment trend 15%, view volume 15%, view trend 20%.
-- Posts with majority negative comment sentiment are excluded.

WITH params AS (
  SELECT
    CURRENT_TIMESTAMP AS as_of,
    INTERVAL '7 days'  AS lookback,
    INTERVAL '24 hours' AS recent_window,
    INTERVAL '24 hours' AS prior_window
),

post_comments AS (
  SELECT
    pc.post,
    COUNT(*) AS comment_total,
    COUNT(*) FILTER (
      WHERE pc.timestamp >= p.as_of - p.recent_window
    ) AS comments_recent,
    COUNT(*) FILTER (
      WHERE pc.timestamp >= p.as_of - p.prior_window * 2
        AND pc.timestamp <  p.as_of - p.prior_window
    ) AS comments_prior,
    COUNT(*) FILTER (WHERE pca.sentiment < -20) AS negative_comments
  FROM PostComment pc
  JOIN PostCommentAnalysis pca ON pca.comment = pc.id
  CROSS JOIN params p
  WHERE pc.timestamp >= p.as_of - p.lookback
  GROUP BY pc.post
),

eligible_posts AS (
  -- High-quality posts only; drop threads dominated by negative sentiment
  SELECT pa.post
  FROM PostAnalysis pa
  LEFT JOIN post_comments pc ON pc.post = pa.post
  WHERE pa.authorship_quality >= 40
    AND (
      COALESCE(pc.comment_total, 0) = 0
      OR pc.negative_comments::DECIMAL / pc.comment_total < 0.5
    )
),

post_views AS (
  SELECT
    pv.post,
    SUM(pv.view_count) AS views_total,
    SUM(pv.view_count) FILTER (
      WHERE pv.hour >= p.as_of - p.recent_window
    ) AS views_recent,
    SUM(pv.view_count) FILTER (
      WHERE pv.hour >= p.as_of - p.prior_window * 2
        AND pv.hour <  p.as_of - p.prior_window
    ) AS views_prior
  FROM PostViews pv
  CROSS JOIN params p
  WHERE pv.hour >= p.as_of - p.lookback
  GROUP BY pv.post
),

post_topic_scores AS (
  SELECT
    pat.topic,
    pat.post,
    pat.relevance,
    (pa.authorship_quality / 100.0 * 0.65)
      + (pa.fact_density / 100.0 * 0.35)          AS quality_score,
    COALESCE(pc.comment_total, 0)                   AS comment_total,
    COALESCE(pc.comments_recent, 0)                 AS comments_recent,
    GREATEST(
      COALESCE(pc.comments_recent, 0)
        - COALESCE(pc.comments_prior, 0),
      0
    )                                               AS comment_trend,
    COALESCE(pc.comments_recent, 0)::DECIMAL
      / EXTRACT(EPOCH FROM (SELECT recent_window FROM params)) * 3600
                                                    AS comment_frequency,
    COALESCE(pv.views_total, 0)                     AS views_total,
    GREATEST(
      COALESCE(pv.views_recent, 0)
        - COALESCE(pv.views_prior, 0),
      0
    )                                               AS view_trend
  FROM PostAnalysisTopic pat
  JOIN PostAnalysis pa       ON pa.post = pat.post
  JOIN eligible_posts ep     ON ep.post = pa.post
  LEFT JOIN post_comments pc ON pc.post = pa.post
  LEFT JOIN post_views pv    ON pv.post = pa.post
  WHERE pat.relevance >= 0.30
),

topic_rollups AS (
  -- Relevance-weighted rollup: a post about AI at 90% counts more than AI at 20%
  SELECT
    pts.topic,
    SUM(pts.relevance * pts.quality_score)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_quality,
    SUM(pts.relevance * pts.comment_total)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_comments,
    SUM(pts.relevance * pts.comment_frequency)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_comment_frequency,
    SUM(pts.relevance * pts.comment_trend)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_comment_trend,
    SUM(pts.relevance * pts.views_total)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_views,
    SUM(pts.relevance * pts.view_trend)
      / NULLIF(SUM(pts.relevance), 0)              AS avg_view_trend,
    COUNT(DISTINCT pts.post)                        AS post_count
  FROM post_topic_scores pts
  GROUP BY pts.topic
  HAVING COUNT(DISTINCT pts.post) >= 2
),

topic_percentiles AS (
  SELECT
    tr.*,
    PERCENT_RANK() OVER (ORDER BY avg_quality)           AS quality_pct,
    PERCENT_RANK() OVER (ORDER BY avg_comments)          AS comments_pct,
    PERCENT_RANK() OVER (ORDER BY avg_comment_frequency) AS comment_freq_pct,
    PERCENT_RANK() OVER (ORDER BY avg_comment_trend)     AS comment_trend_pct,
    PERCENT_RANK() OVER (ORDER BY avg_views)             AS views_pct,
    PERCENT_RANK() OVER (ORDER BY avg_view_trend)        AS view_trend_pct
  FROM topic_rollups tr
),

ranked_topics AS (
  SELECT
    t.id   AS topic_id,
    t.name AS topic_name,
    tp.post_count,
    ROUND((
        0.20 * tp.quality_pct
      + 0.15 * tp.comments_pct
      + 0.15 * tp.comment_freq_pct
      + 0.15 * tp.comment_trend_pct
      + 0.15 * tp.views_pct
      + 0.20 * tp.view_trend_pct
    ) * 100, 2) AS trend_score,
    RANK() OVER (
      ORDER BY (
          0.20 * tp.quality_pct
        + 0.15 * tp.comments_pct
        + 0.15 * tp.comment_freq_pct
        + 0.15 * tp.comment_trend_pct
        + 0.15 * tp.views_pct
        + 0.20 * tp.view_trend_pct
      ) DESC
    ) AS rank
  FROM topic_percentiles tp
  JOIN Topic t ON t.id = tp.topic
)

SELECT
  topic_id,
  topic_name,
  post_count,
  trend_score,
  rank
FROM ranked_topics
WHERE rank <= 10
ORDER BY rank;
```

Clicking any one of the 5 Trends should take the user to a page that produces a finite feed of posts matching that trend.

## Infrastructure

Let's assume the current application runs in a basic AWS stack:

- Route53 domain (signalboard.com) pointed to the CF distro
- CloudFront distribution 
- Application Load balancer
- ECS service that horizontally scales serving the main application
- DocumentDB cluster for the primary application data
- OpenSearch (ElasticSearch) cluster to better serve complicated queries
  - This could be limited to a set of recent data rather than the full load
  - Results can be hydrated from the MongoDB source of truth

### To build the new feature:

- SNS Topics:
  - post_created
  - comment_created
  - post_viewed
- SQS queues
  - post_created_handler
  - comment_created_handler
  - post_viewed_handler
- New ECS service, not behind ALB, to handle queues
  - This service can not be deployed with CodeDeploy and instead will rely on rolling deployment by updating the ECS service configuration.
  - This service will poll the queues for incoming events and handle them.
- EventBridge rule to drive the scheduled job
- StepFunctions state machine to drive the scheduled Trends build
  - Step 1: ECS task to re-check duplicate topics
  - Step 2: ECS task to identify trending topics
  - Step 3 fan out: ECS task for each trending topic to pre-load search results for that trend, loading up to 100 posts that match
  - Step 4: ECS task to generate a Trending Post with links to the topics based on the top posts for each topic. The post MAY cite particular trending posts and MUST link to all top 5 trending topics.

### Client-side Telemetry:

To capture View data, the client must be fitted with a telemetry library like Amplitude. It should emit events:

- post viewed by user
- post out of view by user - with time calculation for how long the post was in view
- consider separate events for "views" in feed vs detail view

### Future design

SQS and SNS are cheap, but may not be suitable for large data streams. An SQS queue can only be polled for up to 10 messages at once. FIFO is not important in this design, so the poller can scale to handle 1000 messages at once by scaling up tasks. 

Replace the SNS topics with a single Kinesis stream or with Kafka Topics. This will add cost and complexity, but will scale better to fit load.

At this point the event handlers can be moved to Flink.

## Observability & operations

Each event handler must have a Dead Letter Queue - we must see events that fail.

Event handlers must produce logs with appropriate levels - we must be able to see error logs.

### Monitors

- P3 - Too many error logs in N minutes
- P3 - Too many dead letters in queue
- P3 - Age of oldest message too high (queue isn't processing fast enough)
- P1 - Messages available vs messages received (messages are not processing at all)
- P3 - CPU usage too high in worker task
- P3 - Available memory too low in worker task
- P3 - Database CPU usage too high
- P3 (may escalate) - Too many slow queries
- Continue to monitor
  - application error rate
  - application latency
  - application throughput

## Security & privacy

This feature, on its own, does not create any new ingress vectors. No new inputs - purely analysis of existing data.

It doesn't create a new privacy concern as it only processes data we already received.

The algorithm does create a way for users to game the system. We'll highlight that under Risks.

## Rollout

1. Add the client-side telemetry emitting events
2. Add event emitters for both client-side and server-side events.
3. Add event handlers and the state machine - all the backend processing for the feature
4. Release the front-end experience behind a feature flag.

## Success metrics

- Views and other engagement on TrendPost posts
- Views and other engagement site-wide
- Sentiment analysis on TrendPost post comments
- $$ - The case study doesn't define the business model, but is revenue increasing QoQ? What about QoQ ad buys? Can ads on the TrendPost be sold at a premium?
- No change in overall web application latency or error rate

## Risks & open questions

**Users may hate it**. A negative trend in success metrics may indicate negative sentiment toward the feature. Make it easy to disable behind a feature flag.

**AI is costly**. Much of this process is AI-driven. Right-size model selection for each task. Consider fine tuning a self-hosted model to reduce costs.

**AI can miss**. Whether it's a matter of fine-tuning prompts or model selection, AI might produce a post that groups posts about Apple computers with farming. Worse than boring users, it might fail in memeable ways.

**Data accumulates fast**. A popular site will accumulate a lot of posts and comments already, but this will result in a lot more data, such as the "views" table.