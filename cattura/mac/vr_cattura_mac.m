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
//   vr_cattura_mac cavo         con AudioLab Cavo (anche prima di macOS 14.2): mette
//                               come uscita «uscita attuale + Cavo» e registra dal Cavo
//   vr_cattura_mac ripristina   rimette l'uscita di prima se una cattura col Cavo si è
//                               interrotta di colpo
//   vr_cattura_mac uscita       uscita attuale: {"ok":true,"uid":"…","nome":"…","vera":true}
//   vr_cattura_mac imposta_uscita UID   (dopo l'installazione del Cavo macOS lo sceglie da solo)
//   vr_cattura_mac uscite       uscite vere: {"ok":true,"attuale":"UID","uscite":[{"uid","nome"}]}
//   vr_cattura_mac frequenze UID           frequenze dell'uscita: {"ok":true,"attuale":48000,"frequenze":[…]}
//   vr_cattura_mac imposta_frequenza UID HZ   cambia la frequenza dell'uscita
//   vr_cattura_mac microfono    permesso «Microfono» di VinylRecord: concesso, negato, limitato,
//                               da_chiedere (senza, gli ingressi danno solo silenzio)
// Durante la cattura: audio su stdout (float32, 2 canali alternati), messaggi
// su stderr (righe JSON, la prima dice rate e dispositivo). Si ferma quando
// stdin si chiude.
//
// Compilazione (universale, gira anche su macOS 10.15 dove risponde che serve
// macOS 14.2):
//   clang -fobjc-arc -O2 -mmacosx-version-min=10.15 -arch x86_64 -arch arm64 \
//     -framework Foundation -framework AppKit -framework CoreAudio -framework AVFoundation \
//     -o vr_cattura_mac vr_cattura_mac.m

#import <Foundation/Foundation.h>
#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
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

#define VERSIONE 2
#define CAVO_UID "AudioLab Cavo_UID"
#define USCITA_UID "it.audiolab.vinylrecord.uscita"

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

static BOOL cavo_installato(void);

static int non_supportato(BOOL su_stdout) {
    NSString *r = [NSString stringWithFormat:@"{\"ok\":false,\"supportato\":false,\"per_app\":false,"
                   @"\"app\":[],\"cavo\":%@,\"errore\":\"serve macOS 14.2 o più recente\"}",
                   cavo_installato() ? @"true" : @"false"];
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

// ------------------------------------------------------------- AudioLab Cavo
static AudioObjectID dispositivo_da_uid(NSString *uid) {
    AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyDevices);
    UInt32 n = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, NULL, &n) != noErr) return 0;
    UInt32 quanti = n / sizeof(AudioObjectID);
    AudioObjectID *ids = calloc(quanti ? quanti : 1, sizeof(AudioObjectID));
    AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, &n, ids);
    quanti = n / sizeof(AudioObjectID);
    AudioObjectID trovato = kAudioObjectUnknown;
    for (UInt32 i = 0; i < quanti; i++) {
        if ([stringa(ids[i], kAudioDevicePropertyDeviceUID) isEqualToString:uid]) { trovato = ids[i]; break; }
    }
    free(ids);
    return trovato;
}

static BOOL cavo_installato(void) { return dispositivo_da_uid(@CAVO_UID) != kAudioObjectUnknown; }

// uscita vera (casse, cuffie, scheda): né il cavo né un dispositivo aggregato
static BOOL uscita_vera(AudioObjectID d) {
    if (d == kAudioObjectUnknown) return NO;
    NSString *uid = stringa(d, kAudioDevicePropertyDeviceUID);
    if (!uid || [uid hasPrefix:@"AudioLab Cavo"] || [uid isEqualToString:@USCITA_UID]) return NO;
    AudioObjectPropertyAddress at = indirizzo(kAudioDevicePropertyTransportType);
    UInt32 tipo = 0, n = sizeof(tipo);
    AudioObjectGetPropertyData(d, &at, 0, NULL, &n, &tipo);
    if (tipo == kAudioDeviceTransportTypeAggregate) return NO;
    AudioObjectPropertyAddress ah = indirizzo(kAudioDevicePropertyIsHidden);
    UInt32 nascosto = 0;
    n = sizeof(nascosto);
    AudioObjectGetPropertyData(d, &ah, 0, NULL, &n, &nascosto);
    if (nascosto) return NO;
    AudioObjectPropertyAddress as = {kAudioDevicePropertyStreams, kAudioObjectPropertyScopeOutput, 0};
    n = 0;
    AudioObjectGetPropertyDataSize(d, &as, 0, NULL, &n);
    return n > 0;
}

static AudioObjectID prima_uscita_vera(void) {
    AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyDevices);
    UInt32 n = 0;
    if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, NULL, &n) != noErr) return 0;
    UInt32 quanti = n / sizeof(AudioObjectID);
    AudioObjectID *ids = calloc(quanti ? quanti : 1, sizeof(AudioObjectID));
    AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, &n, ids);
    quanti = n / sizeof(AudioObjectID);
    AudioObjectID r = kAudioObjectUnknown;
    for (UInt32 i = 0; i < quanti && r == kAudioObjectUnknown; i++)
        if (uscita_vera(ids[i])) r = ids[i];
    free(ids);
    return r;
}

static NSString *file_uscita_precedente(void) {
    NSString *c = [NSHomeDirectory() stringByAppendingPathComponent:
                   @"Library/Application Support/AudioLab VinylRecord"];
    [[NSFileManager defaultManager] createDirectoryAtPath:c withIntermediateDirectories:YES
                                               attributes:nil error:nil];
    return [c stringByAppendingPathComponent:@"uscita_precedente.txt"];
}

static void imposta_uscita(AudioObjectID d) {
    AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyDefaultOutputDevice);
    AudioObjectSetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, sizeof(d), &d);
}

// rimette l'uscita salvata e toglie l'uscita multipla rimasta da una cattura interrotta
static int ripristina(BOOL stampa) {
    AudioObjectID agg = dispositivo_da_uid(@USCITA_UID);
    NSString *f = file_uscita_precedente();
    NSString *prima = [NSString stringWithContentsOfFile:f encoding:NSUTF8StringEncoding error:nil];
    BOOL fatto = NO;
    if (agg != kAudioObjectUnknown) {
        AudioObjectID d = prima.length ? dispositivo_da_uid(prima) : kAudioObjectUnknown;
        if (d == kAudioObjectUnknown) d = prima_uscita_vera();
        if (d != kAudioObjectUnknown && uscita_predefinita() == agg) imposta_uscita(d);
        AudioHardwareDestroyAggregateDevice(agg);
        fatto = YES;
    }
    [[NSFileManager defaultManager] removeItemAtPath:f error:nil];
    if (stampa)
        scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"ripristinato\":%@}",
                             fatto ? @"true" : @"false"]);
    return 0;
}

static int cattura_cavo(void) {
    ripristina(NO);                                  // eventuali avanzi di prima
    AudioObjectID cavo = dispositivo_da_uid(@CAVO_UID);
    if (cavo == kAudioObjectUnknown)
        return errore(@"AudioLab Cavo non è installato (Informazioni → Impostazioni)", 0);
    AudioObjectID uscita = uscita_predefinita();
    if (!uscita_vera(uscita)) uscita = prima_uscita_vera();   // per esempio il cavo appena installato
    NSString *uid_uscita = stringa(uscita, kAudioDevicePropertyDeviceUID);
    if (uscita == kAudioObjectUnknown || !uid_uscita || uscita == cavo)
        return errore(@"scegli prima l'uscita audio del Mac (casse o cuffie) nelle Impostazioni di "
                      @"Sistema → Suono", 0);
    NSString *nome = stringa(uscita, kAudioObjectPropertyName) ?: @"uscita";

    // il cavo alla stessa frequenza dell'uscita: niente conversioni
    Float64 rate = frequenza(uscita);
    if (rate > 0) {
        AudioObjectPropertyAddress ar = indirizzo(kAudioDevicePropertyNominalSampleRate);
        AudioObjectSetPropertyData(cavo, &ar, 0, NULL, sizeof(rate), &rate);
    }

    // uscita multipla (pubblica, altrimenti non può fare da uscita del Mac)
    [uid_uscita writeToFile:file_uscita_precedente() atomically:YES encoding:NSUTF8StringEncoding error:nil];
    NSDictionary *desc = @{
        @kAudioAggregateDeviceNameKey: [NSString stringWithFormat:@"%@ + AudioLab Cavo", nome],
        @kAudioAggregateDeviceUIDKey: @USCITA_UID,
        @kAudioAggregateDeviceIsPrivateKey: @NO,
        @kAudioAggregateDeviceIsStackedKey: @YES,
        @kAudioAggregateDeviceMasterSubDeviceKey: uid_uscita,
        @kAudioAggregateDeviceSubDeviceListKey: @[
            @{@kAudioSubDeviceUIDKey: uid_uscita},
            @{@kAudioSubDeviceUIDKey: @CAVO_UID, @kAudioSubDeviceDriftCompensationKey: @YES}],
    };
    AudioObjectID agg = kAudioObjectUnknown;
    OSStatus st = AudioHardwareCreateAggregateDevice((__bridge CFDictionaryRef)desc, &agg);
    if (st != noErr) {
        [[NSFileManager defaultManager] removeItemAtPath:file_uscita_precedente() error:nil];
        return errore(@"non riesco a creare l'uscita multipla col Cavo", st);
    }
    usleep(300000);
    imposta_uscita(agg);

    // registra dall'ingresso del cavo
    dispatch_queue_t coda = dispatch_queue_create("vr_cavo", DISPATCH_QUEUE_SERIAL);
    __block float *buf = NULL;
    __block size_t buf_n = 0;
    AudioDeviceIOProcID proc = NULL;
    st = AudioDeviceCreateIOProcIDWithBlock(&proc, cavo, coda,
        ^(const AudioTimeStamp *now, const AudioBufferList *in, const AudioTimeStamp *t_in,
          AudioBufferList *out, const AudioTimeStamp *t_out) {
            if (!in || in->mNumberBuffers == 0) return;
            UInt32 ch = in->mBuffers[0].mNumberChannels ? in->mBuffers[0].mNumberChannels : 2;
            UInt32 frame = in->mBuffers[0].mDataByteSize / (sizeof(float) * ch);
            if (!frame) return;
            if (buf_n < (size_t)frame * 2) {
                free(buf);
                buf_n = (size_t)frame * 2;
                buf = malloc(buf_n * sizeof(float));
            }
            const float *x = in->mBuffers[0].mData;
            for (UInt32 i = 0; i < frame; i++) {
                buf[2*i] = x[i*ch];
                buf[2*i+1] = ch > 1 ? x[i*ch+1] : x[i*ch];
            }
            scrivi_audio(buf, (size_t)frame * 2);
        });
    if (st == noErr) st = AudioDeviceStart(cavo, proc);
    if (st != noErr) {
        if (proc) AudioDeviceDestroyIOProcID(cavo, proc);
        ripristina(NO);
        return errore(@"non riesco a registrare da AudioLab Cavo", st);
    }
    scrivi_riga(stderr, [NSString stringWithFormat:
        @"{\"ok\":true,\"versione\":%d,\"rate\":%d,\"canali\":2,\"cavo\":true,\"float\":true,"
        @"\"dispositivo\":%@}", VERSIONE, (int)(frequenza(cavo) + 0.5), json(nome)]);

    char scarto[256];
    while (read(0, scarto, sizeof(scarto)) > 0) {}

    AudioDeviceStop(cavo, proc);
    AudioDeviceDestroyIOProcID(cavo, proc);
    ripristina(NO);
    return 0;
}

// ------------------------------------------------------------- comandi
static int cmd_info(void) {
    BOOL nativa = NO;
    if (@available(macOS 14.2, *)) nativa = YES;
    BOOL cavo = cavo_installato();
    if (!nativa && !cavo) return non_supportato(YES);
    AudioObjectID d = uscita_predefinita();
    if (d == kAudioObjectUnknown) return errore(@"nessuna uscita audio predefinita", 0);
    NSString *nome = stringa(d, kAudioObjectPropertyName) ?: @"uscita predefinita";
    scrivi_riga(stdout, [NSString stringWithFormat:
        @"{\"ok\":true,\"versione\":%d,\"supportato\":%@,\"cavo\":%@,\"rate\":%d,"
        @"\"dispositivo\":%@}", VERSIONE, nativa ? @"true" : @"false", cavo ? @"true" : @"false",
        (int)(frequenza(d) + 0.5), json(nome)]);
    return 0;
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
            @"{\"ok\":true,\"supportato\":true,\"per_app\":true,\"cavo\":%@,\"app\":[%@]}",
            cavo_installato() ? @"true" : @"false", [voci componentsJoinedByString:@","]]);
        return 0;
    }
    return non_supportato(YES);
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
        // il dispositivo interno della cattura alla stessa frequenza dell'uscita del Mac:
        // da solo resterebbe alla sua (di solito 48 kHz) anche se l'uscita è a 44,1
        Float64 voluta = frequenza(uscita);
        if (voluta > 0) {
            AudioObjectPropertyAddress ar = indirizzo(kAudioDevicePropertyNominalSampleRate);
            AudioObjectSetPropertyData(agg, &ar, 0, NULL, sizeof(voluta), &voluta);
            for (int i = 0; i < 20 && (int)(frequenza(agg) + 0.5) != (int)(voluta + 0.5); i++) usleep(50000);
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

        // frequenza vera: quella del dispositivo da cui arriva l'audio (il tap può restare
        // alla sua frequenza anche se l'uscita del Mac è stata cambiata)
        Float64 vera = frequenza(agg);
        if (vera > 0) f.mSampleRate = vera;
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
        if ([cmd isEqualToString:@"cavo"]) return cattura_cavo();
        if ([cmd isEqualToString:@"ripristina"]) return ripristina(YES);
        if ([cmd isEqualToString:@"uscita"]) {
            AudioObjectID d = uscita_predefinita();
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"uid\":%@,\"nome\":%@,\"vera\":%@}",
                json(stringa(d, kAudioDevicePropertyDeviceUID)), json(stringa(d, kAudioObjectPropertyName)),
                uscita_vera(d) ? @"true" : @"false"]);
            return 0;
        }
        if ([cmd isEqualToString:@"frequenze"] && argc > 2) {
            AudioObjectID d = dispositivo_da_uid([NSString stringWithUTF8String:argv[2]]);
            if (d == kAudioObjectUnknown) return errore(@"uscita non trovata", 0);
            AudioObjectPropertyAddress a = indirizzo(kAudioDevicePropertyAvailableNominalSampleRates);
            UInt32 n = 0;
            AudioObjectGetPropertyDataSize(d, &a, 0, NULL, &n);
            UInt32 quanti = n / sizeof(AudioValueRange);
            AudioValueRange *r = calloc(quanti ? quanti : 1, sizeof(AudioValueRange));
            AudioObjectGetPropertyData(d, &a, 0, NULL, &n, r);
            quanti = n / sizeof(AudioValueRange);
            static const double standard[] = {44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000};
            NSMutableArray *voci = [NSMutableArray array];
            for (int k = 0; k < 8; k++) {
                for (UInt32 i = 0; i < quanti; i++) {
                    if (standard[k] >= r[i].mMinimum - 0.5 && standard[k] <= r[i].mMaximum + 0.5) {
                        [voci addObject:[NSString stringWithFormat:@"%d", (int)standard[k]]];
                        break;
                    }
                }
            }
            free(r);
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"attuale\":%d,\"frequenze\":[%@]}",
                (int)(frequenza(d) + 0.5), [voci componentsJoinedByString:@","]]);
            return 0;
        }
        if ([cmd isEqualToString:@"imposta_frequenza"] && argc > 3) {
            AudioObjectID d = dispositivo_da_uid([NSString stringWithUTF8String:argv[2]]);
            if (d == kAudioObjectUnknown) return errore(@"uscita non trovata", 0);
            Float64 hz = atof(argv[3]);
            AudioObjectPropertyAddress a = indirizzo(kAudioDevicePropertyNominalSampleRate);
            OSStatus st = AudioObjectSetPropertyData(d, &a, 0, NULL, sizeof(hz), &hz);
            if (st != noErr) return errore(@"l'uscita non accetta questa frequenza", st);
            for (int i = 0; i < 20 && (int)(frequenza(d) + 0.5) != (int)(hz + 0.5); i++) usleep(50000);
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"attuale\":%d}",
                                 (int)(frequenza(d) + 0.5)]);
            return 0;
        }
        if ([cmd isEqualToString:@"microfono"]) {
            NSString *st = @"sconosciuto";
            if (@available(macOS 10.14, *)) {
                switch ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio]) {
                    case AVAuthorizationStatusAuthorized: st = @"concesso"; break;
                    case AVAuthorizationStatusDenied: st = @"negato"; break;
                    case AVAuthorizationStatusRestricted: st = @"limitato"; break;
                    case AVAuthorizationStatusNotDetermined: st = @"da_chiedere"; break;
                }
            }
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"stato\":%@}", json(st)]);
            return 0;
        }
        if ([cmd isEqualToString:@"uscite"]) {
            AudioObjectPropertyAddress a = indirizzo(kAudioHardwarePropertyDevices);
            UInt32 n = 0;
            AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, NULL, &n);
            UInt32 quanti = n / sizeof(AudioObjectID);
            AudioObjectID *ids = calloc(quanti ? quanti : 1, sizeof(AudioObjectID));
            AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, NULL, &n, ids);
            quanti = n / sizeof(AudioObjectID);
            NSMutableArray *voci = [NSMutableArray array];
            for (UInt32 i = 0; i < quanti; i++) {
                if (!uscita_vera(ids[i])) continue;
                [voci addObject:[NSString stringWithFormat:@"{\"uid\":%@,\"nome\":%@}",
                    json(stringa(ids[i], kAudioDevicePropertyDeviceUID)),
                    json(stringa(ids[i], kAudioObjectPropertyName))]];
            }
            free(ids);
            NSString *prima = [NSString stringWithContentsOfFile:file_uscita_precedente()
                                                        encoding:NSUTF8StringEncoding error:nil];
            AudioObjectID att = uscita_predefinita();
            NSString *uid_att = uscita_vera(att) ? stringa(att, kAudioDevicePropertyDeviceUID) : prima;
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"attuale\":%@,\"uscite\":[%@]}",
                json(uid_att), [voci componentsJoinedByString:@","]]);
            return 0;
        }
        if ([cmd isEqualToString:@"imposta_uscita"] && argc > 2) {
            AudioObjectID d = dispositivo_da_uid([NSString stringWithUTF8String:argv[2]]);
            if (!uscita_vera(d)) d = prima_uscita_vera();
            if (d == kAudioObjectUnknown) return errore(@"nessuna uscita trovata", 0);
            imposta_uscita(d);
            scrivi_riga(stdout, [NSString stringWithFormat:@"{\"ok\":true,\"nome\":%@}",
                                 json(stringa(d, kAudioObjectPropertyName))]);
            return 0;
        }
        if ([cmd isEqualToString:@"app"] && argc > 2) {
            int pid = atoi(argv[2]);
            if (pid <= 0) return errore(@"PID non valido", 0);
            return cattura(pid);
        }
        return errore(@"uso: vr_cattura_mac --versione | info | sessioni | sistema | app PID | "
                      @"cavo | ripristina", 0);
    }
}
