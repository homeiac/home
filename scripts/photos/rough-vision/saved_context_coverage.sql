-- Reports the most recent completed inventory check. Refresh with
-- count_saved_context.py; reading this query does not touch the source ledgers.
WITH latest AS (
    SELECT check_id, checked_at
    FROM household_video_action_evaluation.saved_context_checks
    ORDER BY checked_at DESC, check_id DESC
    LIMIT 1
)
SELECT
    l.check_id::text AS check_id,
    l.checked_at::text AS checked_at,
    CASE WHEN GROUPING(v.cricket) = 1 THEN 'all'
         WHEN v.cricket THEN 'cricket' ELSE 'other' END AS cohort,
    count(*) AS video_count,
    count(*) FILTER (WHERE NOT caption_saved) AS captions_missing,
    count(*) FILTER (WHERE audio_disposition = 'transcript_saved') AS transcripts_saved,
    count(*) FILTER (WHERE audio_disposition = 'no_speech_or_audio') AS no_speech_or_audio,
    count(*) FILTER (WHERE audio_disposition NOT IN (
        'transcript_saved', 'no_speech_or_audio'
    )) AS transcript_unresolved,
    count(*) FILTER (WHERE audio_disposition = 'uncertain_speech') AS uncertain_speech,
    count(*) FILTER (WHERE audio_disposition = 'no_matching_caption_job') AS no_matching_caption_job
FROM latest l
JOIN household_video_action_evaluation.saved_context_video_coverage v USING (check_id)
GROUP BY l.check_id, l.checked_at, GROUPING SETS ((), (v.cricket))
ORDER BY cohort;
