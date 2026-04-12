
import os
import threading

try:
    import winsound
    WINSOUND_AVAILABLE = True
except ImportError:
    WINSOUND_AVAILABLE = False

SOUND_SUCCESS = "assets/audio/success-input.wav"
SOUND_FAILED = "assets/audio/failed-input.wav"


class AudioPlayer:
    """Play audio feedback for successful and failed operations"""
    
    @staticmethod
    def play_success():
        """Play success sound"""
        def play():
            try:
                if WINSOUND_AVAILABLE:
                    if os.path.exists(SOUND_SUCCESS):
                        winsound.PlaySound(SOUND_SUCCESS, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    else:
                        winsound.Beep(1000, 300)
                        winsound.Beep(1500, 200)
            except Exception as e:
                print(f"[AUDIO] Failed to play success sound: {e}")
        
        threading.Thread(target=play, daemon=True).start()
    
    @staticmethod
    def play_failed():
        """Play failed sound"""
        def play():
            try:
                if WINSOUND_AVAILABLE:
                    if os.path.exists(SOUND_FAILED):
                        winsound.PlaySound(SOUND_FAILED, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    else:
                        winsound.Beep(800, 500)
                        winsound.Beep(600, 300)
            except Exception as e:
                print(f"[AUDIO] Failed to play failed sound: {e}")
        
        threading.Thread(target=play, daemon=True).start()
