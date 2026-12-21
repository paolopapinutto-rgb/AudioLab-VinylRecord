// vr_cattura_mac: cattura del suono del Mac (tutto o di una sola app) per
// AudioLab - VinylRecord, con i «process tap» di Core Audio (macOS 14.2 o più
// recente). Niente driver da installare: il tap si aggancia all'uscita del Mac
// e lascia sentire il suono come prima.
//
// Stesso funzionamento di vr_cattura.exe (Windows):
//   vr_cattura_mac --versione   numero di versione
//   vr_cattura_mac info         {"ok":true,"rate":48000,"dispositivo":"…"}
//   vr_cattura_mac sessioni     app che usano l'audio
//   vr_cattura_mac sistema      cattura tutto il suono del Mac
//   vr_cattura_mac app PID      cattura solo l'app PID (con i suoi processi di aiuto)
// Durante la cattura: audio su stdout (float32, 2 canali alternati), messaggi
// su stderr (righe JSON, la prima dice rate e dispositivo). Si ferma quando
// stdin si chiude.
//
// Compilazione (universale, gira anche su macOS 10.15 dove risponde che serve
// macOS 14.2):
//   clang -fobjc-arc -O2 -mmacosx-version-min=10.15 -arch x86_64 -arch arm64 \
//     -framework Foundation -framework AppKit -framework CoreAudio \
//     -o vr_cattura_mac vr_cattura_mac.m

#import <Foundation/Foundation.h>
#import <AppKit/AppKit.h>
#import <CoreAudio/CoreAudio.h>
#if __has_include(<CoreAudio/AudioHardwareTapping.h>)
#import <CoreAudio/AudioHardwareTapping.h>
#import <CoreAudio/CATapDescription.h>
#endif
#include <dlfcn.h>
#include <libproc.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>

#define VERSIONE 1

static NSString *json(NSString *s) {
    if (!s) return @"\"\"";
    NSMutableString *o = [NSMutableString stringWithString:@"\""];
    for (NSUInteger i = 0; i < s.length; i++) {
        unichar c = [s characterAtIndex:i];
        if (c == '"') [o appendString:@"\\\""];
        else if (c == '\\') [o appendString:@"\\\\"];
        else if (c < 0x20) [o appendFormat:@"\\u%04x", c];
        else [o appendFormat:@"%C", c];
    }
    [o appendString:@"\""];
    return o;
}

static void scrivi_riga(FILE *f, NSString *riga) {
    fputs([riga UTF8String], f);
    fputc('\n', f);
    fflush(f);
}

static NSString *codice(OSStatus st) {
    UInt32 b = CFSwapInt32HostToBig((UInt32)st);
    char c[5] = {0};
    memcpy(c, &b, 4);
    BOOL leggibile = YES;
    for (int i = 0; i < 4; i++) if (c[i] < 32 || c[i] > 126) leggibile = NO;
    return leggibile ? [NSString stringWithFormat:@" (codice '%s')", c]
                     : [NSString stringWithFormat:@" (codice %d)", (int)st];
}

static int errore(NSString *testo, OSStatus st) {
    NSString *t = st ? [testo stringByAppendingString:codice(st)] : testo;
    scrivi_riga(stderr, [NSString stringWithFormat:@"{\"ok\":false,\"errore\":%@}", json(t)]);
    return 1;
}

static int non_supportato(BOOL su_stdout) {
    NSString *r = @"{\"ok\":false,\"supportato\":false,\"per_app\":false,\"app\":[],"
                  @"\"errore\":\"serve macOS 14.2 o più recente\"}";
    scrivi_riga(su_stdout ? stdout : stderr, r);
    return 1;
}

// ------------------------------------------------------------- proprietà
static AudioObjectPropertyAddress indirizzo(AudioObjectPropertySelector sel) {
    AudioObjectPropertyAddress a = {sel, kAudioObjectPropertyScopeGlobal, 0};
    return a;
}

static AudioObjectID uscita_predefinita(void) {
    AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyDefaultOutputDevice);
    AudioObjectID d = kAudioObjectUnknown;
    UInt32 n = sizeof(d);
    AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, &n, &d);
    return d;
}

static NSString *stringa(AudioObjectID o, AudioObjectPropertySelector sel) {
    AudioObjectPropertyAddress a = indirizzo(sel);
    CFStringRef s = NULL;
    UInt32 n = sizeof(s);
    if (AudioObjectGetPropertyData(o, &a, 0, NULL, &n, &s) != noErr || !s) return nil;
    return (__bridge_transfer NSString *)s;
}

static double frequenza(AudioObjectID d) {
    AudioObjectPropertyAddress a = indirizzo(kAudioDevicePropertyNominalSampleRate);
    Float64 r = 0;
    UInt32 n = sizeof(r);
    AudioObjectGetPropertyData(d, &a, 0, NULL, &n, &r);
    return r;
}

// processo «responsabile» (l'app vera dietro ai processi di aiuto, per esempio
// Chrome dietro a «Google Chrome Helper», Safari dietro a WebKit)
static pid_t responsabile(pid_t pid) {
    static pid_t (*f)(pid_t) = NULL;
    static BOOL cercata = NO;
    if (!cercata) {
        f = (pid_t (*)(pid_t))dlsym(RTLD_DEFAULT, "responsibility_get_pid_responsible_for_pid");
        cercata = YES;
    }
    pid_t r = f ? f(pid) : pid;
    return r > 0 ? r : pid;
}

static NSString *nome_processo(pid_t pid) {
    NSRunningApplication *a = [NSRunningApplication runningApplicationWithProcessIdentifier:pid];
    if (a.localizedName.length) return a.localizedName;
    char b[PROC_PIDPATHINFO_MAXSIZE] = {0};
    if (proc_name(pid, b, sizeof(b)) > 0) return [NSString stringWithUTF8String:b];
    return [NSString stringWithFormat:@"processo %d", pid];
}

// ------------------------------------------------------------- comandi
static int cmd_info(void) {
    if (@available(macOS 14.2, *)) {
        AudioObjectID d = uscita_predefinita();
        if (d == kAudioObjectUnknown) return errore(@"nessuna uscita audio predefinita", 0);
        NSString *nome = stringa(d, kAudioObjectPropertyName) ?: @"uscita predefinita";
        scrivi_riga(stdout, [NSString stringWithFormat:
            @"{\"ok\":true,\"versione\":%d,\"supportato\":true,\"rate\":%d,\"dispositivo\":%@}",
            VERSIONE, (int)(frequenza(d) + 0.5), json(nome)]);
        return 0;
    }
    return non_supportato(YES);
}

static NSArray *processi_audio(void) API_AVAILABLE(macos(14.2)) {
    AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyProcessObjectList);
    UInt32 n = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, NULL, &n) != noErr) return @[];
    UInt32 quanti = n / sizeof(AudioObjectID);
    AudioObjectID *ids = calloc(quanti ? quanti : 1, sizeof(AudioObjectID));
    AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, &n, ids);
    quanti = n / sizeof(AudioObjectID);
    NSMutableArray *r = [NSMutableArray array];
    for (UInt32 i = 0; i < quanti; i++) {
        AudioObjectPropertyAddress ap = indirizzo(kAudioProcessPropertyPID);
        pid_t pid = 0;
        UInt32 m = sizeof(pid);
        if (AudioObjectGetPropertyData(ids[i], &ap, 0, NULL, &m, &pid) != noErr) continue;
        AudioObjectPropertyAddress ao = indirizzo(kAudioProcessPropertyIsRunningOutput);
        UInt32 suona = 0;
        m = sizeof(suona);
        AudioObjectGetPropertyData(ids[i], &ao, 0, NULL, &m, &suona);
        [r addObject:@{@"oggetto": @(ids[i]), @"pid": @(pid), @"suona": @(suona != 0),
                       @"resp": @(responsabile(pid))}];
    }
    free(ids);
    return r;
}

static int cmd_sessioni(void) {
    if (@available(macOS 14.2, *)) {
        pid_t io = responsabile(getpid());
        NSMutableDictionary *app = [NSMutableDictionary dictionary];   // pid -> dict
        for (NSDictionary *p in processi_audio()) {
            pid_t r = [p[@"resp"] intValue];
            if (r == io || r == getpid() || r == getppid()) continue;
            NSRunningApplication *ra = [NSRunningApplication runningApplicationWithProcessIdentifier:r];
            // solo le app vere (con l'icona nel Dock), non i servizi di sistema
            if (!ra || ra.activationPolicy != NSApplicationActivationPolicyRegular) continue;
            NSMutableDictionary *d = app[@(r)];
            if (!d) {
                d = [@{@"pid": @(r), @"nome": nome_processo(r),
                       @"exe": ra.bundleIdentifier ?: @"", @"attiva": @NO} mutableCopy];
                app[@(r)] = d;
            }
            if ([p[@"suona"] boolValue]) d[@"attiva"] = @YES;
        }
        NSMutableArray *voci = [NSMutableArray array];
        for (NSDictionary *d in app.allValues) {
            [voci addObject:[NSString stringWithFormat:
                @"{\"pid\":%d,\"nome\":%@,\"exe\":%@,\"attiva\":%@}", [d[@"pid"] intValue],
                json(d[@"nome"]), json(d[@"exe"]), [d[@"attiva"] boolValue] ? @"true" : @"false"]];
        }
        scrivi_riga(stdout, [NSString stringWithFormat:
            @"{\"ok\":true,\"supportato\":true,\"per_app\":true,\"app\":[%@]}",
            [voci componentsJoinedByString:@","]]);
        return 0;
    }
    return non_supportato(YES);
}

// stdout: scrive tutto o esce (VinylRecord ha chiuso)
static void scrivi_audio(const float *dati, size_t campioni) {
    const char *p = (const char *)dati;
    size_t resto = campioni * sizeof(float);
    while (resto) {
        ssize_t n = write(1, p, resto);
        if (n <= 0) _exit(0);
        p += n;
        resto -= (size_t)n;
    }
}

static int cattura(pid_t pid_app) {
    if (@available(macOS 14.2, *)) {
        AudioObjectID uscita = uscita_predefinita();
        NSString *nome = stringa(uscita, kAudioObjectPropertyName) ?: @"uscita predefinita";

        CATapDescription *desc;
        if (pid_app > 0) {
            NSMutableArray *oggetti = [NSMutableArray array];
            for (NSDictionary *p in processi_audio()) {
                if ([p[@"pid"] intValue] == pid_app || [p[@"resp"] intValue] == pid_app)
                    [oggetti addObject:p[@"oggetto"]];
            }
            if (oggetti.count == 0)
                return errore(@"l'app non sta usando l'audio: avvia la riproduzione e premi ↻", 0);
            desc = [[CATapDescription alloc] initStereoMixdownOfProcesses:oggetti];
        } else {
            desc = [[CATapDescription alloc] initStereoGlobalTapButExcludeProcesses:@[]];
        }
        desc.name = @"VinylRecord";

        AudioObjectID tap = kAudioObjectUnknown;
        OSStatus st = AudioHardwareCreateProcessTap(desc, &tap);
        if (st != noErr || tap == kAudioObjectUnknown)
            return errore(@"macOS non permette di catturare l'audio (controlla Privacy e sicurezza → "
                          @"Registrazione schermo e audio di sistema)", st);

        AudioStreamBasicDescription f = {0};
        AudioObjectPropertyAddress af = indirizzo(kAudioTapPropertyFormat);
        UInt32 n = sizeof(f);
        st = AudioObjectGetPropertyData(tap, &af, 0, NULL, &n, &f);
        if (st != noErr || f.mSampleRate <= 0) {
            AudioHardwareDestroyProcessTap(tap);
            return errore(@"formato della cattura sconosciuto", st);
        }
        BOOL separati = (f.mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0;
        UInt32 canali = f.mChannelsPerFrame ? f.mChannelsPerFrame : 2;

        // dispositivo aggregato privato con il solo tap: da lì arriva l'audio
        NSDictionary *agg_desc = @{
            @kAudioAggregateDeviceNameKey: @"VinylRecord cattura",
            @kAudioAggregateDeviceUIDKey: [NSUUID UUID].UUIDString,
            @kAudioAggregateDeviceIsPrivateKey: @YES,
            @kAudioAggregateDeviceIsStackedKey: @NO,
            @kAudioAggregateDeviceTapAutoStartKey: @YES,
            @kAudioAggregateDeviceSubDeviceListKey: @[],
            @kAudioAggregateDeviceTapListKey: @[@{
                @kAudioSubTapDriftCompensationKey: @YES,
                @kAudioSubTapUIDKey: desc.UUID.UUIDString}],
        };
        AudioObjectID agg = kAudioObjectUnknown;
        st = AudioHardwareCreateAggregateDevice((__bridge CFDictionaryRef)agg_desc, &agg);
        if (st != noErr) {
            AudioHardwareDestroyProcessTap(tap);
            return errore(@"non riesco a preparare la cattura", st);
        }

        dispatch_queue_t coda = dispatch_queue_create("vr_cattura", DISPATCH_QUEUE_SERIAL);
        __block float *buf = NULL;
        __block size_t buf_n = 0;
        AudioDeviceIOProcID proc = NULL;
        st = AudioDeviceCreateIOProcIDWithBlock(&proc, agg, coda,
            ^(const AudioTimeStamp *now, const AudioBufferList *in, const AudioTimeStamp *t_in,
              AudioBufferList *out, const AudioTimeStamp *t_out) {
                if (!in || in->mNumberBuffers == 0) return;
                UInt32 frame;
                if (separati) {
                    frame = in->mBuffers[0].mDataByteSize / sizeof(float);
                } else {
                    UInt32 ch = in->mBuffers[0].mNumberChannels ? in->mBuffers[0].mNumberChannels : canali;
                    frame = in->mBuffers[0].mDataByteSize / (sizeof(float) * ch);
                }
                if (!frame) return;
                if (buf_n < (size_t)frame * 2) {
                    free(buf);
                    buf_n = (size_t)frame * 2;
                    buf = malloc(buf_n * sizeof(float));
                }
                if (separati) {
                    const float *l = in->mBuffers[0].mData;
                    const float *r = in->mNumberBuffers > 1 ? in->mBuffers[1].mData : l;
                    for (UInt32 i = 0; i < frame; i++) { buf[2*i] = l[i]; buf[2*i+1] = r[i]; }
                } else {
                    const float *x = in->mBuffers[0].mData;
                    UInt32 ch = in->mBuffers[0].mNumberChannels ? in->mBuffers[0].mNumberChannels : canali;
                    for (UInt32 i = 0; i < frame; i++) {
                        buf[2*i] = x[i*ch];
                        buf[2*i+1] = ch > 1 ? x[i*ch+1] : x[i*ch];
                    }
                }
                scrivi_audio(buf, (size_t)frame * 2);
            });
        if (st == noErr) st = AudioDeviceStart(agg, proc);
        if (st != noErr) {
            if (proc) AudioDeviceDestroyIOProcID(agg, proc);
            AudioHardwareDestroyAggregateDevice(agg);
            AudioHardwareDestroyProcessTap(tap);
            return errore(@"non riesco ad avviare la cattura", st);
        }

        NSString *testa = pid_app > 0
            ? [NSString stringWithFormat:@"{\"ok\":true,\"versione\":%d,\"rate\":%d,\"canali\":2,"
               @"\"app\":%d,\"float\":true,\"dispositivo\":%@}", VERSIONE,
               (int)(f.mSampleRate + 0.5), pid_app, json(nome)]
            : [NSString stringWithFormat:@"{\"ok\":true,\"versione\":%d,\"rate\":%d,\"canali\":2,"
               @"\"float\":true,\"dispositivo\":%@}", VERSIONE, (int)(f.mSampleRate + 0.5),
               json(nome)];
        scrivi_riga(stderr, testa);

        // si ferma quando VinylRecord chiude stdin
        char scarto[256];
        while (read(0, scarto, sizeof(scarto)) > 0) {}

        AudioDeviceStop(agg, proc);
        AudioDeviceDestroyIOProcID(agg, proc);
        AudioHardwareDestroyAggregateDevice(agg);
        AudioHardwareDestroyProcessTap(tap);
        return 0;
    }
    return non_supportato(NO);
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        signal(SIGPIPE, SIG_IGN);
        NSString *cmd = argc > 1 ? [NSString stringWithUTF8String:argv[1]] : @"";
        if ([cmd isEqualToString:@"--versione"]) {
            printf("vr_cattura_mac %d\n", VERSIONE);
            return 0;
        }
        if ([cmd isEqualToString:@"info"]) return cmd_info();
        if ([cmd isEqualToString:@"sessioni"]) return cmd_sessioni();
        if ([cmd isEqualToString:@"sistema"]) return cattura(0);
        if ([cmd isEqualToString:@"app"] && argc > 2) {
            int pid = atoi(argv[2]);
            if (pid <= 0) return errore(@"PID non valido", 0);
            return cattura(pid);
        }
        return errore(@"uso: vr_cattura_mac --versione | info | sessioni | sistema | app PID", 0);
    }
}
