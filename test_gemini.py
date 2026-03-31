# test_gemini.py — quick sanity check, delete later
from gemini_service import merge_transcripts, summarize_meeting

# Fake transcript to test summarization without audio
fake_transcripts = {
    "Pratham": "So I think we should go with card layout for the landing page. Something like Stripe. I'll have the mockup ready by tomorrow. We need the brand colors from design team though.",
    "Rahul": "Card layout works. I'll use Tailwind. Need the API response format from backend for the pricing section. I can do the hero section by day after."
}

merged = merge_transcripts(fake_transcripts)
print("=== MERGED ===")
print(merged)
print()

summary = summarize_meeting(merged, "review", ["Pratham", "Rahul"])
print("=== SUMMARY ===")
import json
print(json.dumps(summary, indent=2))
