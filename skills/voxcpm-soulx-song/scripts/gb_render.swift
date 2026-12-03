import Foundation
import AVFoundation
import AudioToolbox

struct NoteEvent: Decodable {
    let start: Double
    let dur: Double
    let note: UInt8
    let vel: UInt8
    let ch: UInt8?
}

struct CCEvent: Decodable {
    let time: Double
    let cc: UInt8
    let val: UInt8
    let ch: UInt8?
}

struct PitchBendEvent: Decodable {
    let time: Double
    let val: UInt16
    let ch: UInt8?
}

struct Reverb2Config: Decodable {
    let dryWetMix: Float?
    let gain: Float?
    let minDelayTime: Float?
    let maxDelayTime: Float?
    let decayTimeAt0Hz: Float?
    let decayTimeAtNyquist: Float?
    let randomizeReflections: Float?
}

struct MultibandConfig: Decodable {
    let pregain: Float?
    let postgain: Float?
    let crossover1: Float?
    let crossover2: Float?
    let crossover3: Float?
    let threshold1: Float?
    let threshold2: Float?
    let threshold3: Float?
    let threshold4: Float?
    let headroom1: Float?
    let headroom2: Float?
    let headroom3: Float?
    let headroom4: Float?
    let attackTime: Float?
    let releaseTime: Float?
    let eq1: Float?
    let eq2: Float?
    let eq3: Float?
    let eq4: Float?
}

struct LimiterConfig: Decodable {
    let attackTime: Float?
    let decayTime: Float?
    let preGain: Float?
}

struct FXConfig: Decodable {
    let reverb2: Reverb2Config?
    let multiband: MultibandConfig?
    let limiter: LimiterConfig?
}

struct RenderSpec: Decodable {
    let exsPath: String
    let outWav: String
    let duration: Double
    let events: [NoteEvent]
    let ccEvents: [CCEvent]?
    let pitchBendEvents: [PitchBendEvent]?
    let fx: FXConfig?
}

struct FXOnlySpec: Decodable {
    let inWav: String
    let outWav: String
    let tailSec: Double?
    let fx: FXConfig
}

enum ScheduledActionKind {
    case noteOn(note: UInt8, vel: UInt8, ch: UInt8)
    case noteOff(note: UInt8, ch: UInt8)
    case cc(cc: UInt8, val: UInt8, ch: UInt8)
    case pitchBend(val: UInt16, ch: UInt8)

    var sortPriority: Int {
        switch self {
        case .noteOff: return 0
        case .cc, .pitchBend: return 1
        case .noteOn: return 2
        }
    }
}

struct ScheduledAction {
    let frame: Int64
    let kind: ScheduledActionKind
}

func setAUParam(_ node: AVAudioUnit, _ paramID: AudioUnitParameterID, _ value: Float?) {
    guard let v = value else { return }
    AudioUnitSetParameter(node.audioUnit, paramID, kAudioUnitScope_Global, 0, Float32(v), 0)
}

func makeAppleFXNodes(_ fx: FXConfig?, engine: AVAudioEngine) -> [AVAudioUnit] {
    guard let fx = fx else { return [] }
    var nodes: [AVAudioUnit] = []

    if let r = fx.reverb2 {
        let desc = AudioComponentDescription(
            componentType: kAudioUnitType_Effect,
            componentSubType: kAudioUnitSubType_Reverb2,
            componentManufacturer: kAudioUnitManufacturer_Apple,
            componentFlags: 0,
            componentFlagsMask: 0
        )
        let unit = AVAudioUnitEffect(audioComponentDescription: desc)
        engine.attach(unit)
        setAUParam(unit, kReverb2Param_DryWetMix, r.dryWetMix ?? 22.0)
        setAUParam(unit, kReverb2Param_Gain, r.gain)
        setAUParam(unit, kReverb2Param_MinDelayTime, r.minDelayTime)
        setAUParam(unit, kReverb2Param_MaxDelayTime, r.maxDelayTime)
        setAUParam(unit, kReverb2Param_DecayTimeAt0Hz, r.decayTimeAt0Hz ?? 1.6)
        setAUParam(unit, kReverb2Param_DecayTimeAtNyquist, r.decayTimeAtNyquist ?? 0.9)
        setAUParam(unit, kReverb2Param_RandomizeReflections, r.randomizeReflections)
        nodes.append(unit)
    }

    if let m = fx.multiband {
        let desc = AudioComponentDescription(
            componentType: kAudioUnitType_Effect,
            componentSubType: kAudioUnitSubType_MultiBandCompressor,
            componentManufacturer: kAudioUnitManufacturer_Apple,
            componentFlags: 0,
            componentFlagsMask: 0
        )
        let unit = AVAudioUnitEffect(audioComponentDescription: desc)
        engine.attach(unit)
        setAUParam(unit, kMultibandCompressorParam_Pregain, m.pregain)
        setAUParam(unit, kMultibandCompressorParam_Postgain, m.postgain)
        setAUParam(unit, kMultibandCompressorParam_Crossover1, m.crossover1)
        setAUParam(unit, kMultibandCompressorParam_Crossover2, m.crossover2)
        setAUParam(unit, kMultibandCompressorParam_Crossover3, m.crossover3)
        setAUParam(unit, kMultibandCompressorParam_Threshold1, m.threshold1)
        setAUParam(unit, kMultibandCompressorParam_Threshold2, m.threshold2)
        setAUParam(unit, kMultibandCompressorParam_Threshold3, m.threshold3)
        setAUParam(unit, kMultibandCompressorParam_Threshold4, m.threshold4)
        setAUParam(unit, kMultibandCompressorParam_Headroom1, m.headroom1)
        setAUParam(unit, kMultibandCompressorParam_Headroom2, m.headroom2)
        setAUParam(unit, kMultibandCompressorParam_Headroom3, m.headroom3)
        setAUParam(unit, kMultibandCompressorParam_Headroom4, m.headroom4)
        setAUParam(unit, kMultibandCompressorParam_AttackTime, m.attackTime)
        setAUParam(unit, kMultibandCompressorParam_ReleaseTime, m.releaseTime)
        setAUParam(unit, kMultibandCompressorParam_EQ1, m.eq1)
        setAUParam(unit, kMultibandCompressorParam_EQ2, m.eq2)
        setAUParam(unit, kMultibandCompressorParam_EQ3, m.eq3)
        setAUParam(unit, kMultibandCompressorParam_EQ4, m.eq4)
        nodes.append(unit)
    }

    if let l = fx.limiter {
        let desc = AudioComponentDescription(
            componentType: kAudioUnitType_Effect,
            componentSubType: kAudioUnitSubType_PeakLimiter,
            componentManufacturer: kAudioUnitManufacturer_Apple,
            componentFlags: 0,
            componentFlagsMask: 0
        )
        let unit = AVAudioUnitEffect(audioComponentDescription: desc)
        engine.attach(unit)
        setAUParam(unit, kLimiterParam_AttackTime, l.attackTime ?? 0.005)
        setAUParam(unit, kLimiterParam_DecayTime, l.decayTime ?? 0.05)
        setAUParam(unit, kLimiterParam_PreGain, l.preGain ?? 0.0)
        nodes.append(unit)
    }

    return nodes
}

func connectChain(_ source: AVAudioNode, fxNodes: [AVAudioUnit], engine: AVAudioEngine, format: AVAudioFormat?, sourceFormat: AVAudioFormat? = nil) {
    if fxNodes.isEmpty {
        engine.connect(source, to: engine.mainMixerNode, format: sourceFormat ?? format)
        return
    }
    if let sf = sourceFormat, let tgtFmt = format, sf != tgtFmt {
        let bridge = AVAudioMixerNode()
        engine.attach(bridge)
        engine.connect(source, to: bridge, format: sf)
        engine.connect(bridge, to: fxNodes[0], format: tgtFmt)
    } else {
        engine.connect(source, to: fxNodes[0], format: format)
    }
    for i in 0..<(fxNodes.count - 1) {
        engine.connect(fxNodes[i], to: fxNodes[i + 1], format: format)
    }
    engine.connect(fxNodes.last!, to: engine.mainMixerNode, format: format)
}

func jsonEscape(_ s: String) -> String {
    var out = "\""
    for ch in s {
        switch ch {
        case "\"": out += "\\\""
        case "\\": out += "\\\\"
        case "\n": out += "\\n"
        case "\r": out += "\\r"
        case "\t": out += "\\t"
        default: out.append(ch)
        }
    }
    out += "\""
    return out
}

func runProbe(exsPath: String, notes: [UInt8]) {
    let sampleRate: Double = 48000.0
    let format = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 2)!
    let engine = AVAudioEngine()
    let sampler = AVAudioUnitSampler()
    engine.attach(sampler)
    engine.connect(sampler, to: engine.mainMixerNode, format: nil)

    do {
        try sampler.loadInstrument(at: URL(fileURLWithPath: exsPath))
    } catch let err as NSError {
        print("{\"ok\": false, \"exsPath\": \(jsonEscape(exsPath)), \"code\": \(err.code), \"domain\": \(jsonEscape(err.domain)), \"error\": \(jsonEscape(err.localizedDescription))}")
        return
    }

    do {
        try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
        try engine.start()
    } catch let err as NSError {
        print("{\"ok\": false, \"exsPath\": \(jsonEscape(exsPath)), \"code\": \(err.code), \"domain\": \(jsonEscape(err.domain)), \"error\": \(jsonEscape(err.localizedDescription))}")
        return
    }

    let chunkSize: AVAudioFrameCount = 512
    let buffer = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: chunkSize)!
    let framesOn: Int64 = Int64(0.16 * sampleRate)
    let framesOff: Int64 = Int64(0.06 * sampleRate)

    var bestNote: UInt8 = notes.first ?? 60
    var bestRms: Double = 0.0
    var maxPeak: Double = 0.0
    var notePairs: [String] = []

    for nt in notes {
        sampler.startNote(nt, withVelocity: 100, onChannel: 0)
        var sqSum: Double = 0.0
        var nSamples: Int64 = 0
        var notePeak: Double = 0.0
        var cur: Int64 = 0
        let totalNoteFrames = framesOn + framesOff
        var stopped = false

        while cur < totalNoteFrames {
            if !stopped && cur >= framesOn {
                sampler.stopNote(nt, onChannel: 0)
                stopped = true
            }
            let nextStop = stopped ? totalNoteFrames : framesOn
            let step = AVAudioFrameCount(min(Int64(chunkSize), max(nextStop - cur, 1)))
            if let status = try? engine.renderOffline(step, to: buffer), status == .success {
                if let chData = buffer.floatChannelData {
                    let count = Int(buffer.frameLength)
                    for ch in 0..<Int(buffer.format.channelCount) {
                        let ptr = chData[ch]
                        for i in 0..<count {
                            let v = Double(ptr[i])
                            let av = abs(v)
                            if av > notePeak { notePeak = av }
                            sqSum += v * v
                            nSamples += 1
                        }
                    }
                }
            }
            cur += Int64(step)
        }

        let rms = nSamples > 0 ? sqrt(sqSum / Double(nSamples)) : 0.0
        if notePeak > maxPeak { maxPeak = notePeak }
        if rms > bestRms {
            bestRms = rms
            bestNote = nt
        }
        notePairs.append("\"\(nt)\": {\"rms\": \(String(format: "%.6f", rms)), \"peak\": \(String(format: "%.6f", notePeak))}")
    }

    engine.stop()
    let audible = maxPeak > 1e-4
    let statsJson = "{" + notePairs.joined(separator: ", ") + "}"
    print("{\"ok\": true, \"exsPath\": \(jsonEscape(exsPath)), \"audible\": \(audible ? "true" : "false"), \"bestNote\": \(bestNote), \"rms\": \(String(format: "%.6f", bestRms)), \"peak\": \(String(format: "%.6f", maxPeak)), \"noteStats\": \(statsJson)}")
}

func runExsRender(specPath: String) throws {
    let specURL = URL(fileURLWithPath: specPath)
    let spec = try JSONDecoder().decode(RenderSpec.self, from: try Data(contentsOf: specURL))

    let sampleRate: Double = 48000.0
    let format = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 2)!
    let engine = AVAudioEngine()
    let sampler = AVAudioUnitSampler()
    engine.attach(sampler)
    try sampler.loadInstrument(at: URL(fileURLWithPath: spec.exsPath))

    let fxNodes = makeAppleFXNodes(spec.fx, engine: engine)
    connectChain(sampler, fxNodes: fxNodes, engine: engine, format: nil)

    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
    try engine.start()

    var actions: [ScheduledAction] = []
    actions.reserveCapacity(spec.events.count * 2 + (spec.ccEvents?.count ?? 0) + (spec.pitchBendEvents?.count ?? 0))
    for ev in spec.events {
        let ch = ev.ch ?? 0
        let onFrame = max(Int64((ev.start * sampleRate).rounded()), 0)
        let offFrame = max(onFrame + max(Int64((ev.dur * sampleRate).rounded()), 1), onFrame + 1)
        actions.append(ScheduledAction(frame: onFrame, kind: .noteOn(note: ev.note, vel: ev.vel, ch: ch)))
        actions.append(ScheduledAction(frame: offFrame, kind: .noteOff(note: ev.note, ch: ch)))
    }
    for c in spec.ccEvents ?? [] {
        let f = max(Int64((c.time * sampleRate).rounded()), 0)
        actions.append(ScheduledAction(frame: f, kind: .cc(cc: c.cc, val: c.val, ch: c.ch ?? 0)))
    }
    for p in spec.pitchBendEvents ?? [] {
        let f = max(Int64((p.time * sampleRate).rounded()), 0)
        actions.append(ScheduledAction(frame: f, kind: .pitchBend(val: p.val, ch: p.ch ?? 0)))
    }
    actions.sort {
        if $0.frame != $1.frame { return $0.frame < $1.frame }
        return $0.kind.sortPriority < $1.kind.sortPriority
    }

    let outURL = URL(fileURLWithPath: spec.outWav)
    if FileManager.default.fileExists(atPath: outURL.path) {
        try FileManager.default.removeItem(at: outURL)
    }
    let outFile = try AVAudioFile(forWriting: outURL, settings: format.settings, commonFormat: .pcmFormatFloat32, interleaved: false)

    let totalFrames = Int64((spec.duration * sampleRate).rounded())
    let chunkSize: AVAudioFrameCount = 512
    let buffer = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: chunkSize)!
    var curFrame: Int64 = 0
    var actIdx = 0

    while curFrame < totalFrames {
        while actIdx < actions.count && actions[actIdx].frame <= curFrame {
            switch actions[actIdx].kind {
            case let .noteOn(note, vel, ch):
                sampler.startNote(note, withVelocity: vel, onChannel: ch)
            case let .noteOff(note, ch):
                sampler.stopNote(note, onChannel: ch)
            case let .cc(cc, val, ch):
                sampler.sendController(cc, withValue: val, onChannel: ch)
            case let .pitchBend(val, ch):
                sampler.sendPitchBend(val, onChannel: ch)
            }
            actIdx += 1
        }

        let nextActionFrame = (actIdx < actions.count) ? actions[actIdx].frame : totalFrames
        let framesToNext = nextActionFrame - curFrame
        let framesThisStep = AVAudioFrameCount(min(Int64(chunkSize), min(totalFrames - curFrame, max(framesToNext, 1))))

        let status = try engine.renderOffline(framesThisStep, to: buffer)
        if status == .success {
            try outFile.write(from: buffer)
        } else if status == .error {
            fputs("Offline render error at frame \(curFrame)\n", stderr)
            exit(2)
        }
        curFrame += Int64(framesThisStep)
    }

    engine.stop()
    print("Rendered \(spec.outWav) (\(spec.duration)s, \(spec.events.count) notes, \(spec.ccEvents?.count ?? 0) CCs)")
}

func runFxWav(specPath: String) throws {
    let specURL = URL(fileURLWithPath: specPath)
    let spec = try JSONDecoder().decode(FXOnlySpec.self, from: try Data(contentsOf: specURL))

    let inFile = try AVAudioFile(forReading: URL(fileURLWithPath: spec.inWav))
    let sampleRate: Double = 48000.0
    let format = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 2)!
    let engine = AVAudioEngine()
    let player = AVAudioPlayerNode()
    engine.attach(player)

    let fxNodes = makeAppleFXNodes(spec.fx, engine: engine)
    connectChain(player, fxNodes: fxNodes, engine: engine, format: format, sourceFormat: inFile.processingFormat)

    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
    try engine.start()

    player.scheduleSegment(inFile, startingFrame: 0, frameCount: AVAudioFrameCount(inFile.length), at: nil, completionHandler: nil)
    player.play()

    let outURL = URL(fileURLWithPath: spec.outWav)
    if FileManager.default.fileExists(atPath: outURL.path) {
        try FileManager.default.removeItem(at: outURL)
    }
    let outFile = try AVAudioFile(forWriting: outURL, settings: format.settings, commonFormat: .pcmFormatFloat32, interleaved: false)

    let inSec = Double(inFile.length) / inFile.processingFormat.sampleRate
    let totalSec = inSec + (spec.tailSec ?? 0.0)
    let totalFrames = Int64((totalSec * sampleRate).rounded())
    let chunkSize: AVAudioFrameCount = 1024
    let buffer = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: chunkSize)!
    var curFrame: Int64 = 0

    while curFrame < totalFrames {
        let framesThisStep = AVAudioFrameCount(min(Int64(chunkSize), totalFrames - curFrame))
        let status = try engine.renderOffline(framesThisStep, to: buffer)
        if status == .success {
            try outFile.write(from: buffer)
        } else if status == .error {
            fputs("Offline FX render error at frame \(curFrame)\n", stderr)
            exit(2)
        }
        curFrame += Int64(framesThisStep)
    }

    player.stop()
    engine.stop()
    print("Processed FX \(spec.outWav) (\(String(format: "%.3f", totalSec))s)")
}

func printUsage() {
    fputs("""
    Usage:
      gb_render <spec.json>                      Render EXS instrument (+ optional ccEvents / fx)
      gb_render --fx <fx_spec.json>              Apply Apple AU chain (reverb2 / multiband / limiter) to WAV
      gb_render --probe <exs_path> [notes_csv]   Probe EXS load & MIDI note audibility as JSON

    """, stderr)
}

let args = CommandLine.arguments
if args.count < 2 || args[1] == "--help" || args[1] == "-h" {
    printUsage()
    exit(args.count < 2 ? 1 : 0)
}

if args[1] == "--probe" {
    guard args.count >= 3 else {
        printUsage()
        exit(1)
    }
    let notes: [UInt8]
    if args.count >= 4 {
        let parsed = args[3].split(separator: ",").compactMap { UInt8($0.trimmingCharacters(in: .whitespaces)) }
        notes = parsed.isEmpty ? [60, 48, 36, 38, 42, 54, 70] : parsed
    } else {
        notes = [60, 48, 36, 38, 42, 54, 70]
    }
    runProbe(exsPath: args[2], notes: notes)
} else if args[1] == "--fx" {
    guard args.count == 3 else {
        printUsage()
        exit(1)
    }
    try runFxWav(specPath: args[2])
} else {
    guard args.count == 2 else {
        printUsage()
        exit(1)
    }
    try runExsRender(specPath: args[1])
}
