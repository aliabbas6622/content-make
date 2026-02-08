import json
import os
from mcq_processor import load_excel, deduplicate_mcqs, build_topic_payload, count_tokens

def test_mcq_logic():
    print("--- Testing MCQ Logic ---")
    
    # 1. Test loading excel
    excel_path = "sample_mcqs.xlsx"
    if not os.path.exists(excel_path):
        print(f"Error: {excel_path} not found.")
        return
        
    try:
        data = load_excel(excel_path)
        print(f"Successfully loaded {len(data)} topics.")
        for topic, mcqs in data.items():
            print(f"  - {topic}: {len(mcqs)} MCQs")
    except Exception as e:
        print(f"Failed to load excel: {e}")
        return

    # 2. Test Deduplication
    for topic, mcqs in data.items():
        print(f"\nDeduplicating topic: {topic}")
        deduped = deduplicate_mcqs(mcqs, max_count=25)
        print(f"  Original: {len(mcqs)}, Deduped: {len(deduped)}")
        
        # 3. Test Payload and Token Counting
        payload = build_topic_payload(topic, deduped, version=1, max_tokens=300)
        payload_json = json.dumps(payload, indent=2)
        tokens = count_tokens(payload_json)
        
        print(f"  Payload MCQs: {len(payload['mcq_examples'])}")
        print(f"  Token count: {tokens}")
        if tokens > 300:
            print("  WARNING: Token count exceeds 300!")
        else:
            print("  Token count is safe (< 300).")
            
        # Verify structure
        example = payload['mcq_examples'][0]
        if 'options' in example or 'OptionA' in example:
            print("  ERROR: Options included in payload!")
        else:
            print("  Payload structure is correct (no options).")

if __name__ == "__main__":
    test_mcq_logic()
