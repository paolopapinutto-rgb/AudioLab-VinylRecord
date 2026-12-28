// vr_cattura.exe - cattura del "suono del computer" per VinylRecord (Windows).
//
// Usa il loopback di WASAPI sull'uscita audio predefinita: registra quello che
// va agli altoparlanti o alle cuffie, in digitale, al formato del mixer di
// Windows (di solito 48 kHz float).
//
// Uso:
//   vr_cattura.exe --versione   stampa la versione
//   vr_cattura.exe info [ID]    stampa una riga JSON con frequenza e uscita (ID: un'uscita
//                               scelta invece di quella predefinita)
//   vr_cattura.exe uscite       stampa una riga JSON con le uscite attive:
//                               {"ok":true,"attuale":"ID","uscite":[{"uid":"ID","nome":"..."}]}
//   vr_cattura.exe sessioni     stampa una riga JSON con le app che hanno l'audio
//                               aperto su una qualsiasi uscita e se Windows permette
//                               di registrarle una per una (Windows 11)
//   vr_cattura.exe sistema [ID] scrive su stderr una riga JSON di intestazione,
//                               poi su stdout l'audio: float32, 2 canali alternati.
//                               Si ferma quando stdin viene chiuso. Con ID registra
//                               quell'uscita (per esempio Cavo 1) senza cambiare
//                               quella predefinita di Windows.
//   vr_cattura.exe instrada PID [ID]   manda l'audio dell'app PID sull'uscita ID (senza ID:
//                               di nuovo sulla predefinita), come Impostazioni -> Audio ->
//                               Mixer volume. Funzione di Windows non documentata.
//   vr_cattura.exe instradamento PID   uscita su cui Windows manda l'app ("" = predefinita)
//   vr_cattura.exe app PID      come "sistema", ma solo l'audio del processo PID e
//                               dei suoi figli (process loopback, Windows 11)
//
// Gli errori sono righe JSON su stderr: {"ok":false,"errore":"..."}.
//
// Quando nessun programma suona, Windows smette di mandare pacchetti al
// loopback: per avere comunque un flusso continuo (pause vere nel file) si
// tiene aperto sulla stessa uscita un flusso di silenzio.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmreg.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <audiopolicy.h>
#include <propsys.h>
#include <inspectable.h>
#include <roapi.h>
#include <winstring.h>
#include <fcntl.h>
#include <io.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wctype.h>

#include <algorithm>
#include <atomic>
#include <string>
#include <thread>
#include <vector>

#ifndef VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK
#define VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK L"VAD\\Process_Loopback"
#endif

static const int VERSIONE = 4;
static const DWORD BUILD_PER_APP = 20348;   // prima build con il process loopback
static const REFERENCE_TIME BUFFER_100NS = 2000000;   // 200 ms

// PKEY_Device_FriendlyName
static const PROPERTYKEY PK_NOME = {
    {0xa45c254e, 0xdf1c, 0x4efd, {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}}, 14};

template <class T> static void rilascia(T*& p) {
    if (p) {
        p->Release();
        p = nullptr;
    }
}

static std::string utf8(const wchar_t* w) {
    if (!w) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 1) return std::string();
    std::string s(n - 1, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    return s;
}

static std::string json(const std::string& s) {
    std::string o = "\"";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') {
            o += '\\';
            o += (char)c;
        } else if (c < 0x20) {
            char b[8];
            sprintf_s(b, sizeof(b), "\\u%04x", c);
            o += b;
        } else {
            o += (char)c;
        }
    }
    return o + "\"";
}

static void errore(const char* testo, HRESULT hr, int codice) {
    char b[64];
    sprintf_s(b, sizeof(b), " (codice 0x%08lX)", (unsigned long)hr);
    std::string riga = std::string("{\"ok\":false,\"errore\":") + json(std::string(testo) + b) + "}\n";
    fputs(riga.c_str(), stderr);
    fflush(stderr);
    exit(codice);
}

struct Formato {
    int rate;
    int canali;
    int bit;        // bit del contenitore di ogni campione
    bool flt;       // virgola mobile
    int blocco;     // byte per frame
};

static Formato leggi_formato(const WAVEFORMATEX* f) {
    Formato r;
    r.rate = (int)f->nSamplesPerSec;
    r.canali = (int)f->nChannels;
    r.bit = (int)f->wBitsPerSample;
    r.blocco = (int)f->nBlockAlign;
    r.flt = (f->wFormatTag == WAVE_FORMAT_IEEE_FLOAT);
    if (f->wFormatTag == WAVE_FORMAT_EXTENSIBLE && f->cbSize >= 22) {
        const WAVEFORMATEXTENSIBLE* e = (const WAVEFORMATEXTENSIBLE*)f;
        r.flt = (e->SubFormat.Data1 == 3);   // KSDATAFORMAT_SUBTYPE_IEEE_FLOAT
    }
    return r;
}

static bool formato_gestito(const Formato& f) {
    if (f.canali < 1) return false;
    if (f.flt) return f.bit == 32 || f.bit == 64;
    return f.bit == 16 || f.bit == 24 || f.bit == 32;
}

static float campione(const BYTE* p, const Formato& f) {
    if (f.flt) {
        if (f.bit == 32) {
            float v;
            memcpy(&v, p, 4);
            return v;
        }
        double d;
        memcpy(&d, p, 8);
        return (float)d;
    }
    if (f.bit == 16) {
        int16_t x;
        memcpy(&x, p, 2);
        return x / 32768.0f;
    }
    if (f.bit == 24) {
        int32_t x = (int32_t)(((uint32_t)p[0] << 8) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 24));
        return (float)(x / 2147483648.0);
    }
    int32_t x;
    memcpy(&x, p, 4);
    return (float)(x / 2147483648.0);
}

// frame del mixer -> float stereo (si tengono i primi due canali)
static void converti(const BYTE* d, UINT32 n, const Formato& f, std::vector<float>& out) {
    out.resize((size_t)n * 2);
    const int bc = f.bit / 8;
    for (UINT32 i = 0; i < n; i++) {
        const BYTE* fr = d + (size_t)i * f.blocco;
        float l = campione(fr, f);
        float r = f.canali >= 2 ? campione(fr + bc, f) : l;
        out[2 * (size_t)i] = l;
        out[2 * (size_t)i + 1] = r;
    }
}


// ---------------------------------------------------------------- versione di Windows
static DWORD build_windows() {
    typedef LONG(WINAPI * RtlGetVersionFn)(PRTL_OSVERSIONINFOW);
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return 0;
    RtlGetVersionFn f = (RtlGetVersionFn)GetProcAddress(ntdll, "RtlGetVersion");
    if (!f) return 0;
    RTL_OSVERSIONINFOW v = {};
    v.dwOSVersionInfoSize = sizeof(v);
    if (f(&v) != 0) return 0;
    return v.dwBuildNumber;
}

// ---------------------------------------------------------------- nome di un processo
static std::wstring percorso_processo(DWORD pid) {
    std::wstring r;
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!h) return r;
    wchar_t buf[MAX_PATH * 2];
    DWORD n = MAX_PATH * 2;
    if (QueryFullProcessImageNameW(h, 0, buf, &n)) r.assign(buf, n);
    CloseHandle(h);
    return r;
}

static std::wstring descrizione_file(const std::wstring& percorso) {
    DWORD z = 0;
    DWORD n = GetFileVersionInfoSizeW(percorso.c_str(), &z);
    if (!n) return L"";
    std::vector<BYTE> dati(n);
    if (!GetFileVersionInfoW(percorso.c_str(), 0, n, dati.data())) return L"";
    struct Lingua {
        WORD lingua, codice;
    }* tr = nullptr;
    UINT lt = 0;
    if (!VerQueryValueW(dati.data(), L"\\VarFileInfo\\Translation", (void**)&tr, &lt) || lt < sizeof(Lingua))
        return L"";
    wchar_t chiave[64];
    swprintf_s(chiave, 64, L"\\StringFileInfo\\%04x%04x\\FileDescription", tr[0].lingua, tr[0].codice);
    wchar_t* v = nullptr;
    UINT lv = 0;
    if (VerQueryValueW(dati.data(), chiave, (void**)&v, &lv) && v && lv > 1) return std::wstring(v);
    return L"";
}

static std::wstring nome_file(const std::wstring& percorso) {
    size_t k = percorso.find_last_of(L"\\/");
    return k == std::wstring::npos ? percorso : percorso.substr(k + 1);
}

// ---------------------------------------------------------------- attivazione del process loopback
class Attivazione : public IActivateAudioInterfaceCompletionHandler, public IAgileObject {
    LONG rif = 1;

  public:
    HANDLE fatto;
    HRESULT esito = E_FAIL;
    IAudioClient* client = nullptr;

    Attivazione() { fatto = CreateEventW(nullptr, TRUE, FALSE, nullptr); }
    ~Attivazione() {
        if (fatto) CloseHandle(fatto);
    }
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == __uuidof(IUnknown) || riid == __uuidof(IActivateAudioInterfaceCompletionHandler)) {
            *ppv = static_cast<IActivateAudioInterfaceCompletionHandler*>(this);
        } else if (riid == __uuidof(IAgileObject)) {
            *ppv = static_cast<IAgileObject*>(this);
        } else {
            *ppv = nullptr;
            return E_NOINTERFACE;
        }
        AddRef();
        return S_OK;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return (ULONG)InterlockedIncrement(&rif); }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = (ULONG)InterlockedDecrement(&rif);
        if (!r) delete this;
        return r;
    }
    STDMETHODIMP ActivateCompleted(IActivateAudioInterfaceAsyncOperation* op) override {
        HRESULT hra = E_FAIL;
        IUnknown* u = nullptr;
        HRESULT h = op->GetActivateResult(&hra, &u);
        if (SUCCEEDED(h) && SUCCEEDED(hra) && u) {
            esito = u->QueryInterface(__uuidof(IAudioClient), (void**)&client);
            u->Release();
        } else {
            esito = FAILED(h) ? h : hra;
            if (u) u->Release();
        }
        SetEvent(fatto);
        return S_OK;
    }
};

static IAudioClient* attiva_app(DWORD pid, HRESULT* hr_out) {
    AUDIOCLIENT_ACTIVATION_PARAMS ap = {};
    ap.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    ap.ProcessLoopbackParams.TargetProcessId = pid;
    ap.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;
    PROPVARIANT pv = {};
    pv.vt = VT_BLOB;
    pv.blob.cbSize = sizeof(ap);
    pv.blob.pBlobData = (BYTE*)&ap;
    Attivazione* att = new Attivazione();
    IActivateAudioInterfaceAsyncOperation* op = nullptr;
    HRESULT hr = ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient),
                                             &pv, att, &op);
    IAudioClient* c = nullptr;
    if (SUCCEEDED(hr)) {
        if (WaitForSingleObject(att->fatto, 10000) == WAIT_OBJECT_0) {
            hr = att->esito;
            c = att->client;
            att->client = nullptr;
        } else {
            hr = HRESULT_FROM_WIN32(ERROR_TIMEOUT);
        }
    }
    rilascia(op);
    att->Release();
    *hr_out = hr;
    return SUCCEEDED(hr) ? c : nullptr;
}

// ---------------------------------------------------------------- uscita per app
// Interfaccia non documentata di Windows usata dal Mixer volume (e da EarTrumpet) per
// scegliere l'uscita di una singola app. Dopo i metodi di IInspectable ce ne sono 19
// che qui non servono, poi Set/GetPersistedDefaultAudioEndpoint.
struct IPolicyUscitaApp : public IInspectable {
    virtual HRESULT STDMETHODCALLTYPE m01() = 0; virtual HRESULT STDMETHODCALLTYPE m02() = 0;
    virtual HRESULT STDMETHODCALLTYPE m03() = 0; virtual HRESULT STDMETHODCALLTYPE m04() = 0;
    virtual HRESULT STDMETHODCALLTYPE m05() = 0; virtual HRESULT STDMETHODCALLTYPE m06() = 0;
    virtual HRESULT STDMETHODCALLTYPE m07() = 0; virtual HRESULT STDMETHODCALLTYPE m08() = 0;
    virtual HRESULT STDMETHODCALLTYPE m09() = 0; virtual HRESULT STDMETHODCALLTYPE m10() = 0;
    virtual HRESULT STDMETHODCALLTYPE m11() = 0; virtual HRESULT STDMETHODCALLTYPE m12() = 0;
    virtual HRESULT STDMETHODCALLTYPE m13() = 0; virtual HRESULT STDMETHODCALLTYPE m14() = 0;
    virtual HRESULT STDMETHODCALLTYPE m15() = 0; virtual HRESULT STDMETHODCALLTYPE m16() = 0;
    virtual HRESULT STDMETHODCALLTYPE m17() = 0; virtual HRESULT STDMETHODCALLTYPE m18() = 0;
    virtual HRESULT STDMETHODCALLTYPE m19() = 0;
    virtual HRESULT STDMETHODCALLTYPE SetPersistedDefaultAudioEndpoint(UINT pid, EDataFlow flusso,
                                                                       ERole ruolo, HSTRING id) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetPersistedDefaultAudioEndpoint(UINT pid, EDataFlow flusso,
                                                                       ERole ruolo, HSTRING* id) = 0;
};

static const wchar_t* PREFISSO_ID = L"\\\\?\\SWD#MMDEVAPI#";
static const wchar_t* SUFFISSO_ID = L"#{e6327cad-dcec-4949-ae8a-991e976a79d2}";

static IPolicyUscitaApp* politica_uscite(DWORD build) {
    // Windows 11 / 10 21H2 e poi; prima un altro IID con la stessa forma
    static const IID IID_NUOVO = {0xab3d4648, 0xe242, 0x459f, {0xb0, 0x2f, 0x54, 0x1c, 0x70, 0x30, 0x63, 0x24}};
    static const IID IID_VECCHIO = {0x2a59116d, 0x6c4f, 0x45e0, {0xa7, 0x4f, 0x70, 0x7e, 0x3f, 0xef, 0x92, 0x58}};
    const wchar_t* classe = L"Windows.Media.Internal.AudioPolicyConfig";
    HSTRING hs = nullptr;
    if (FAILED(WindowsCreateString(classe, (UINT32)wcslen(classe), &hs))) return nullptr;
    IPolicyUscitaApp* p = nullptr;
    HRESULT hr = RoGetActivationFactory(hs, build >= 21390 ? IID_NUOVO : IID_VECCHIO, (void**)&p);
    if (FAILED(hr)) hr = RoGetActivationFactory(hs, build >= 21390 ? IID_VECCHIO : IID_NUOVO, (void**)&p);
    WindowsDeleteString(hs);
    return SUCCEEDED(hr) ? p : nullptr;
}

int wmain(int argc, wchar_t** argv) {
    std::wstring cmd = argc > 1 ? argv[1] : L"";
    if (cmd == L"--versione") {
        printf("vr_cattura %d\n", VERSIONE);
        return 0;
    }
    if (cmd == L"instrada" || cmd == L"instradamento") {
        DWORD pid = argc > 2 ? (DWORD)wcstoul(argv[2], nullptr, 10) : 0;
        if (!pid) {
            fputs("uso: vr_cattura.exe instrada PID [ID] | instradamento PID\n", stderr);
            return 1;
        }
        if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) errore("COM non disponibile", E_FAIL, 2);
        IPolicyUscitaApp* pol = politica_uscite(build_windows());
        if (!pol) errore("Questa versione di Windows non permette di scegliere l'uscita di un'app", E_NOINTERFACE, 2);
        if (cmd == L"instradamento") {
            HSTRING hs = nullptr;
            HRESULT hr = pol->GetPersistedDefaultAudioEndpoint(pid, eRender, eMultimedia, &hs);
            if (FAILED(hr)) errore("Non riesco a leggere l'uscita dell'app", hr, 2);
            std::wstring w = hs ? WindowsGetStringRawBuffer(hs, nullptr) : L"";
            if (hs) WindowsDeleteString(hs);
            size_t a = w.find(L"MMDEVAPI#"), b = w.rfind(L"#{");
            std::wstring id = (a != std::wstring::npos && b != std::wstring::npos && b > a + 9)
                                  ? w.substr(a + 9, b - a - 9) : L"";
            printf("{\"ok\":true,\"uid\":%s}\n", json(utf8(id.c_str())).c_str());
            fflush(stdout);
            return 0;
        }
        std::wstring id = argc > 3 ? argv[3] : L"";
        HSTRING hs = nullptr;
        if (!id.empty()) {
            std::wstring pieno = std::wstring(PREFISSO_ID) + id + SUFFISSO_ID;
            if (FAILED(WindowsCreateString(pieno.c_str(), (UINT32)pieno.size(), &hs)))
                errore("ID dell'uscita non valido", E_INVALIDARG, 2);
        }
        HRESULT hr = pol->SetPersistedDefaultAudioEndpoint(pid, eRender, eMultimedia, hs);
        if (SUCCEEDED(hr)) hr = pol->SetPersistedDefaultAudioEndpoint(pid, eRender, eConsole, hs);
        if (hs) WindowsDeleteString(hs);
        if (FAILED(hr)) errore("Windows non ha spostato l'app su quell'uscita", hr, 2);
        printf("{\"ok\":true}\n");
        fflush(stdout);
        return 0;
    }
    if (cmd != L"info" && cmd != L"sistema" && cmd != L"sessioni" && cmd != L"app" &&
        cmd != L"uscite") {
        fputs("uso: vr_cattura.exe info [ID] | uscite | sessioni | sistema [ID] | app PID | --versione\n",
              stderr);
        return 1;
    }
    // uscita scelta (info e sistema): senza, quella predefinita di Windows
    std::wstring id_scelto = (cmd == L"info" || cmd == L"sistema") && argc > 2 ? argv[2] : L"";
    DWORD pid_app = 0;
    if (cmd == L"app") {
        pid_app = argc > 2 ? (DWORD)wcstoul(argv[2], nullptr, 10) : 0;
        if (!pid_app) {
            fputs("uso: vr_cattura.exe app PID\n", stderr);
            return 1;
        }
    }
    const DWORD build = build_windows();

    HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (FAILED(hr)) errore("COM non disponibile", hr, 2);

    IMMDeviceEnumerator* en = nullptr;
    IMMDevice* dev = nullptr;
    IAudioClient* ac = nullptr;
    IAudioCaptureClient* cap = nullptr;
    IAudioClient* rc = nullptr;
    IAudioRenderClient* rend = nullptr;
    WAVEFORMATEX* wf = nullptr;

    hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                          __uuidof(IMMDeviceEnumerator), (void**)&en);
    if (FAILED(hr)) errore("Il servizio audio di Windows non risponde", hr, 2);
    if (cmd == L"uscite") {
        std::wstring id_pred;
        IMMDevice* pred = nullptr;
        if (SUCCEEDED(en->GetDefaultAudioEndpoint(eRender, eConsole, &pred))) {
            LPWSTR w = nullptr;
            if (SUCCEEDED(pred->GetId(&w)) && w) { id_pred = w; CoTaskMemFree(w); }
            rilascia(pred);
        }
        IMMDeviceCollection* tutte = nullptr;
        hr = en->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &tutte);
        if (FAILED(hr)) errore("Non riesco a leggere le uscite audio", hr, 2);
        UINT quante = 0;
        tutte->GetCount(&quante);
        std::string lista = "[";
        for (UINT i = 0; i < quante; i++) {
            IMMDevice* d = nullptr;
            if (FAILED(tutte->Item(i, &d))) continue;
            LPWSTR w = nullptr;
            std::string id8, nome8;
            if (SUCCEEDED(d->GetId(&w)) && w) { id8 = utf8(w); CoTaskMemFree(w); }
            IPropertyStore* pst = nullptr;
            if (SUCCEEDED(d->OpenPropertyStore(STGM_READ, &pst))) {
                PROPVARIANT pv;
                PropVariantInit(&pv);
                if (SUCCEEDED(pst->GetValue(PK_NOME, &pv)) && pv.vt == VT_LPWSTR) nome8 = utf8(pv.pwszVal);
                PropVariantClear(&pv);
                rilascia(pst);
            }
            rilascia(d);
            if (id8.empty()) continue;
            if (lista.size() > 1) lista += ",";
            lista += "{\"uid\":" + json(id8) + ",\"nome\":" + json(nome8.empty() ? id8 : nome8) + "}";
        }
        lista += "]";
        rilascia(tutte);
        printf("{\"ok\":true,\"attuale\":%s,\"uscite\":%s}\n", json(utf8(id_pred.c_str())).c_str(),
               lista.c_str());
        fflush(stdout);
        return 0;
    }

    if (!id_scelto.empty()) {
        hr = en->GetDevice(id_scelto.c_str(), &dev);
        if (FAILED(hr)) errore("L'uscita scelta non c'e' piu' (scollegata o disattivata)", hr, 2);
    } else {
        hr = en->GetDefaultAudioEndpoint(eRender, eConsole, &dev);
        if (FAILED(hr)) errore("Nessuna uscita audio predefinita (altoparlanti o cuffie) attiva", hr, 2);
    }

    std::string nome;
    IPropertyStore* ps = nullptr;
    if (SUCCEEDED(dev->OpenPropertyStore(STGM_READ, &ps))) {
        PROPVARIANT pv;
        PropVariantInit(&pv);
        if (SUCCEEDED(ps->GetValue(PK_NOME, &pv)) && pv.vt == VT_LPWSTR) nome = utf8(pv.pwszVal);
        PropVariantClear(&pv);
        rilascia(ps);
    }

    if (cmd == L"sessioni") {
        // le app che hanno l'audio aperto su QUALSIASI uscita attiva (non solo la
        // predefinita): anche quelle che suonano su un cavo virtuale
        IMMDeviceCollection* tutte = nullptr;
        if (FAILED(en->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &tutte)))
            errore("Non riesco a leggere le uscite audio", E_FAIL, 2);
        UINT quante = 0;
        tutte->GetCount(&quante);
        const DWORD io = GetCurrentProcessId();
        std::vector<std::wstring> visti;
        std::string app = "[";
        for (UINT u = 0; u < quante; u++) {
        IMMDevice* du = nullptr;
        if (FAILED(tutte->Item(u, &du))) continue;
        IAudioSessionManager2* gestore = nullptr;
        IAudioSessionEnumerator* elenco = nullptr;
        if (FAILED(du->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, (void**)&gestore)) ||
            FAILED(gestore->GetSessionEnumerator(&elenco))) {
            rilascia(gestore);
            rilascia(du);
            continue;
        }
        int n = 0;
        elenco->GetCount(&n);
        for (int i = 0; i < n; i++) {
            IAudioSessionControl* sc = nullptr;
            IAudioSessionControl2* sc2 = nullptr;
            if (FAILED(elenco->GetSession(i, &sc))) continue;
            if (SUCCEEDED(sc->QueryInterface(__uuidof(IAudioSessionControl2), (void**)&sc2))) {
                DWORD pid = 0;
                AudioSessionState stato = AudioSessionStateInactive;
                sc2->GetProcessId(&pid);
                sc2->GetState(&stato);
                bool sistema = (sc2->IsSystemSoundsSession() == S_OK);
                if (pid && pid != io && !sistema && stato != AudioSessionStateExpired) {
                    std::wstring per = percorso_processo(pid);
                    std::wstring exe = nome_file(per);
                    std::wstring chiave = exe;
                    std::transform(chiave.begin(), chiave.end(), chiave.begin(), ::towlower);
                    if (!exe.empty() && std::find(visti.begin(), visti.end(), chiave) == visti.end()) {
                        visti.push_back(chiave);
                        std::wstring descr = descrizione_file(per);
                        if (descr.empty()) descr = exe;
                        if (app.size() > 1) app += ",";
                        char b[64];
                        sprintf_s(b, sizeof(b), "{\"pid\":%lu,", (unsigned long)pid);
                        app += b;
                        app += "\"nome\":" + json(utf8(descr.c_str())) + ",\"exe\":" + json(utf8(exe.c_str())) +
                               ",\"attiva\":" + (stato == AudioSessionStateActive ? "true" : "false") + "}";
                    }
                }
            }
            rilascia(sc2);
            rilascia(sc);
        }
        rilascia(elenco);
        rilascia(gestore);
        rilascia(du);
        }
        rilascia(tutte);
        app += "]";
        printf("{\"ok\":true,\"build\":%lu,\"per_app\":%s,\"app\":%s}\n", (unsigned long)build,
               build >= BUILD_PER_APP ? "true" : "false", app.c_str());
        fflush(stdout);
        return 0;
    }

    hr = dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&ac);
    if (FAILED(hr)) errore("Non riesco ad aprire l'uscita audio", hr, 2);
    hr = ac->GetMixFormat(&wf);
    if (FAILED(hr)) errore("Non riesco a leggere il formato dell'uscita audio", hr, 2);
    Formato f = leggi_formato(wf);
    if (!formato_gestito(f)) errore("Formato dell'uscita audio non gestito", E_FAIL, 2);

    char testa[1024];
    sprintf_s(testa, sizeof(testa),
              "{\"ok\":true,\"versione\":%d,\"rate\":%d,\"canali\":2,\"canali_uscita\":%d,"
              "\"bit\":%d,\"float\":%s,\"dispositivo\":%s}\n",
              VERSIONE, f.rate, f.canali, f.bit, f.flt ? "true" : "false", json(nome).c_str());

    if (cmd == L"info") {
        fputs(testa, stdout);
        fflush(stdout);
        CoTaskMemFree(wf);
        rilascia(ac);
        rilascia(dev);
        rilascia(en);
        CoUninitialize();
        return 0;
    }

    HANDLE evento = nullptr;
    if (cmd == L"app") {
        if (build < BUILD_PER_APP)
            errore("Registrare una sola app richiede Windows 11", E_NOTIMPL, 2);
        // il process loopback non ha un formato suo: si chiede float 32 bit stereo alla
        // frequenza dell'uscita (niente ricampionamento); se non va, 16 bit
        IAudioClient* aa = attiva_app(pid_app, &hr);
        if (!aa) errore("Non riesco a collegarmi all'audio di questa app", hr, 2);
        rilascia(ac);
        ac = aa;
        WAVEFORMATEX fa = {};
        fa.wFormatTag = WAVE_FORMAT_IEEE_FLOAT;
        fa.nChannels = 2;
        fa.nSamplesPerSec = (DWORD)f.rate;
        fa.wBitsPerSample = 32;
        fa.nBlockAlign = 8;
        fa.nAvgBytesPerSec = fa.nSamplesPerSec * fa.nBlockAlign;
        evento = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        const DWORD flag = AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
                           AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY;
        hr = ac->Initialize(AUDCLNT_SHAREMODE_SHARED, flag, BUFFER_100NS, 0, &fa, nullptr);
        if (FAILED(hr)) {
            rilascia(ac);
            ac = attiva_app(pid_app, &hr);
            if (!ac) errore("Non riesco a collegarmi all'audio di questa app", hr, 2);
            fa.wFormatTag = WAVE_FORMAT_PCM;
            fa.wBitsPerSample = 16;
            fa.nBlockAlign = 4;
            fa.nAvgBytesPerSec = fa.nSamplesPerSec * fa.nBlockAlign;
            hr = ac->Initialize(AUDCLNT_SHAREMODE_SHARED, flag, BUFFER_100NS, 0, &fa, nullptr);
        }
        if (FAILED(hr)) errore("Non riesco ad avviare la cattura di questa app", hr, 2);
        ac->SetEventHandle(evento);
        f = leggi_formato(&fa);
        hr = ac->GetService(__uuidof(IAudioCaptureClient), (void**)&cap);
        if (FAILED(hr)) errore("Non riesco ad avviare la cattura di questa app", hr, 2);
        sprintf_s(testa, sizeof(testa),
                  "{\"ok\":true,\"versione\":%d,\"rate\":%d,\"canali\":2,\"app\":%lu,\"bit\":%d,"
                  "\"float\":%s,\"dispositivo\":%s}\n",
                  VERSIONE, f.rate, (unsigned long)pid_app, f.bit, f.flt ? "true" : "false",
                  json(nome).c_str());
    } else {
        hr = ac->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK, BUFFER_100NS, 0, wf,
                            nullptr);
        if (FAILED(hr)) errore("Non riesco ad avviare la cattura dell'uscita audio", hr, 2);
        hr = ac->GetService(__uuidof(IAudioCaptureClient), (void**)&cap);
        if (FAILED(hr)) errore("Non riesco ad avviare la cattura dell'uscita audio", hr, 2);
    }

    // flusso di silenzio sulla stessa uscita, perché il loopback non si fermi
    UINT32 rbuf = 0;
    if (cmd == L"sistema" && SUCCEEDED(dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&rc)) &&
        SUCCEEDED(rc->Initialize(AUDCLNT_SHAREMODE_SHARED, 0, BUFFER_100NS, 0, wf, nullptr)) &&
        SUCCEEDED(rc->GetBufferSize(&rbuf)) &&
        SUCCEEDED(rc->GetService(__uuidof(IAudioRenderClient), (void**)&rend))) {
        BYTE* p = nullptr;
        if (SUCCEEDED(rend->GetBuffer(rbuf, &p))) rend->ReleaseBuffer(rbuf, AUDCLNT_BUFFERFLAGS_SILENT);
        rc->Start();
    } else {
        rilascia(rend);
        rilascia(rc);
    }

    _setmode(_fileno(stdout), _O_BINARY);
    fputs(testa, stderr);
    fflush(stderr);

    std::atomic<bool> stop(false);
    std::thread guardia([&stop]() {
        while (fgetc(stdin) != EOF) {
        }
        stop = true;
    });
    guardia.detach();

    hr = ac->Start();
    if (FAILED(hr)) errore("Non riesco ad avviare la cattura dell'uscita audio", hr, 2);

    std::vector<float> buf;
    bool primo = true;
    while (!stop) {
        if (evento)
            WaitForSingleObject(evento, 100);
        else
            Sleep(5);
        if (rend) {
            UINT32 pad = 0;
            if (SUCCEEDED(rc->GetCurrentPadding(&pad)) && rbuf > pad) {
                UINT32 libero = rbuf - pad;
                BYTE* p = nullptr;
                if (SUCCEEDED(rend->GetBuffer(libero, &p)))
                    rend->ReleaseBuffer(libero, AUDCLNT_BUFFERFLAGS_SILENT);
            }
        }
        UINT32 pacchetto = 0;
        hr = cap->GetNextPacketSize(&pacchetto);
        if (FAILED(hr)) errore("L'uscita audio è cambiata o non è più disponibile", hr, 3);
        while (pacchetto > 0 && !stop) {
            BYTE* d = nullptr;
            UINT32 n = 0;
            DWORD fl = 0;
            hr = cap->GetBuffer(&d, &n, &fl, nullptr, nullptr);
            if (FAILED(hr)) errore("L'uscita audio è cambiata o non è più disponibile", hr, 3);
            if (fl & AUDCLNT_BUFFERFLAGS_SILENT)
                buf.assign((size_t)n * 2, 0.0f);
            else
                converti(d, n, f, buf);
            if ((fl & AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY) && !primo) {
                fputs("{\"ok\":true,\"avviso\":\"salto\"}\n", stderr);
                fflush(stderr);
            }
            primo = false;
            cap->ReleaseBuffer(n);
            if (n && fwrite(buf.data(), sizeof(float), (size_t)n * 2, stdout) != (size_t)n * 2) {
                stop = true;    // VinylRecord ha chiuso il collegamento
                break;
            }
            hr = cap->GetNextPacketSize(&pacchetto);
            if (FAILED(hr)) errore("L'uscita audio è cambiata o non è più disponibile", hr, 3);
        }
        fflush(stdout);
    }

    ac->Stop();
    if (rc) rc->Stop();
    if (evento) CloseHandle(evento);
    rilascia(rend);
    rilascia(rc);
    rilascia(cap);
    CoTaskMemFree(wf);
    rilascia(ac);
    rilascia(dev);
    rilascia(en);
    CoUninitialize();
    return 0;
}
