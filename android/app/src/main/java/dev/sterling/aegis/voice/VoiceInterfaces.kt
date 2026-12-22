package dev.sterling.aegis.voice
/** Offline voice interfaces - honest stubs, not implemented. No fake transcripts. */
interface WakeWordDetector { val implemented:Boolean; fun start(onWake:()->Unit):Boolean; fun stop() }
interface OfflineStt { val implemented:Boolean; fun transcribe():Result<String> }
interface TextToSpeechEngine { val implemented:Boolean; fun speak(text:String):Boolean }
class StubWakeWord:WakeWordDetector{override val implemented=false;override fun start(onWake:()->Unit)=false;override fun stop(){}}
class StubOfflineStt:OfflineStt{override val implemented=false;override fun transcribe()=Result.failure(IllegalStateException("Offline STT not implemented yet"))}
class StubTts:TextToSpeechEngine{override val implemented=false;override fun speak(text:String)=false}
