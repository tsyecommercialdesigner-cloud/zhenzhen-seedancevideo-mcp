// Hosted capability probe only. A dynamic block scoped to one disposable local SID.
// No persistent policy, no allow rules, no packet capture.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <fwpmu.h>
#include <sddl.h>
#include <lm.h>
#include <cstdio>
#include <string>
#include <cwchar>
#pragma comment(lib, "fwpuclnt.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "netapi32.lib")

static bool hosted() {
    wchar_t value[64]{};
    return GetEnvironmentVariableW(L"CANDIDATE_RUNNER_ENVIRONMENT",value,64)==13 &&
        !wcscmp(value,L"github-hosted") &&
        GetEnvironmentVariableW(L"GITHUB_ACTIONS",value,64)==4 && !wcscmp(value,L"true") &&
        GetEnvironmentVariableW(L"SEEDANCE_WFP_PROBE",value,64)==10 && !wcscmp(value,L"authorized");
}

static bool identity(const wchar_t* name, const wchar_t* expected) {
    if (wcslen(name)!=18 || wcsncmp(name,L"scnet_",6) ||
        wcsspn(name+6,L"0123456789abcdef")!=12) return false;
    USER_INFO_4* info=nullptr;
    if (NetUserGetInfo(nullptr,name,4,reinterpret_cast<LPBYTE*>(&info))) return false;
    LPWSTR sid=nullptr;
    bool valid=info->usri4_priv==USER_PRIV_USER && info->usri4_comment &&
        !wcscmp(info->usri4_comment,L"Seedance disposable network probe") &&
        ConvertSidToStringSidW(info->usri4_user_sid,&sid) && !wcscmp(sid,expected);
    LocalFree(sid);
    NetApiBufferFree(info);
    return valid;
}

static DWORD install(HANDLE engine, FWP_BYTE_BLOB* sd, const GUID& layer, UINT64* id,
                     decltype(&FwpmFilterAdd0) addFilter = &FwpmFilterAdd0) {
    FWPM_FILTER_CONDITION0 conditions[2]{};
    conditions[0].fieldKey=FWPM_CONDITION_ALE_USER_ID;
    conditions[0].matchType=FWP_MATCH_EQUAL;
    conditions[0].conditionValue.type=FWP_SECURITY_DESCRIPTOR_TYPE;
    conditions[0].conditionValue.sd=sd;
    conditions[1].fieldKey=FWPM_CONDITION_FLAGS;
    conditions[1].matchType=FWP_MATCH_FLAGS_NONE_SET;
    conditions[1].conditionValue.type=FWP_UINT32;
    conditions[1].conditionValue.uint32=FWP_CONDITION_FLAG_IS_LOOPBACK;
    FWPM_FILTER0 rule{};
    rule.displayData.name=const_cast<wchar_t*>(L"Seedance ephemeral egress probe");
    rule.layerKey=layer;
    rule.subLayerKey=FWPM_SUBLAYER_UNIVERSAL;
    rule.action.type=FWP_ACTION_BLOCK;
    rule.numFilterConditions=2;
    rule.filterCondition=conditions;
    return addFilter(engine,&rule,nullptr,id);
}

static bool present(HANDLE engine,UINT64 id) {
    FWPM_FILTER0* rule=nullptr;
    if (FwpmFilterGetById0(engine,id,&rule)) return false;
    bool ok=rule->action.type==FWP_ACTION_BLOCK && rule->numFilterConditions==2;
    FwpmFreeMemory0(reinterpret_cast<void**>(&rule));
    return ok;
}

int wmain(int argc,wchar_t** argv) {
    if (argc!=3 || !hosted() || !identity(argv[1],argv[2])) return 2;
    PSECURITY_DESCRIPTOR descriptor=nullptr;
    DWORD size=0;
    std::wstring sddl=std::wstring(L"O:SYG:SYD:(A;;CC;;;")+argv[2]+L")";
    if (!ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl.c_str(),SDDL_REVISION_1,&descriptor,&size)) return 3;
    FWP_BYTE_BLOB blob{size,static_cast<UINT8*>(descriptor)};
    FWPM_SESSION0 session{};
    session.flags=FWPM_SESSION_FLAG_DYNAMIC;
    HANDLE engine=nullptr;
    UINT64 v4=0,v6=0;
    bool ok=!FwpmEngineOpen0(nullptr,RPC_C_AUTHN_WINNT,nullptr,&session,&engine)
        && !FwpmTransactionBegin0(engine,0)
        && !install(engine,&blob,FWPM_LAYER_ALE_AUTH_CONNECT_V4,&v4)
        && !install(engine,&blob,FWPM_LAYER_ALE_AUTH_CONNECT_V6,&v6)
        && !FwpmTransactionCommit0(engine);
    LocalFree(descriptor);
    int result=4;
    while (ok && present(engine,v4) && present(engine,v6)) {
        puts("active");
        fflush(stdout);
        char command[32]{};
        if (!fgets(command,sizeof(command),stdin)) break;
        if (!strcmp(command,"stop\n")) {result=0;break;}
        if (strcmp(command,"check\n")) break;
    }
    if (engine && FwpmEngineClose0(engine)) return 5;
    return result;
}
