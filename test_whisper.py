import requests
import base64
import json
import sys
import os

# Config
BASE_URL = "http://localhost:8001"

def test_transcription(file_path):
    if not os.path.exists(file_path):
        print(f"Error: File {file_path} not found.")
        return

    print(f"--- Testing Transcription for: {file_path} ---")
    
    # 1. Read and encode audio to base64
    with open(file_path, "rb") as audio_file:
        audio_base64 = base64.b64encode(audio_file.read()).decode('utf-8')

    # 2. Prepare request
    payload = {"audio": audio_base64}
    
    try:
        # 3. Send request
        response = requests.post(f"{BASE_URL}/transcribe", json=payload)
        response.raise_for_status()
        
        # 4. Display result
        result = response.json()
        print(f"Result: {result.get('text', 'No text returned')}")
        
    except Exception as e:
        print(f"Request failed: {e}")

def test_round_trip(text):
    print(f"\n--- Testing Round-Trip (TTS -> ASR) for: '{text}' ---")
    
    try:
        # 1. Generate Speech
        print("Generating speech...")
        speak_payload = {"text": text}
        speak_res = requests.post(f"{BASE_URL}/speak", json=speak_payload)
        speak_res.raise_for_status()
        
        # Save temp file
        temp_file = "temp_roundtrip.mp3"
        with open(temp_file, "wb") as f:
            f.write(speak_res.content)
            
        # 2. Transcribe it back
        print("Transcribing back...")
        test_transcription(temp_file)
        
        # Cleanup
        os.remove(temp_file)
        
    except Exception as e:
        print(f"Round-trip failed: {e}")

if __name__ == "__main__":
    # If a file is passed as argument, test it
    if len(sys.argv) > 1:
        test_transcription(sys.argv[1])
    else:
        # Default tests
        print("No file provided. Running default tests...")
        
        # Test 1: Existing file if it exists
        if os.path.exists("test_voice.mp3"):
            test_transcription("test_voice.mp3")
        
        # Test 2: Round trip with Tunisian Darija
        test_round_trip("مرحبا بك في زيتوني، كيفاش نجم نعاونك اليوم؟")
        
        # Test 3: Round trip with specific olive question
        test_round_trip("شنوة هو أحسن وقت باش نداوي الزيتون من عين الطاوس؟")
