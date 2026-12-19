// SDK-only unit check. No WFP session or local identity is created.
#define wmain hosted_probe_main
#include "../scripts/ci_wfp.cpp"
#undef wmain

static FWP_BYTE_BLOB descriptor{};
static GUID expected{};
static unsigned calls{};

static DWORD WINAPI inspect(HANDLE, const FWPM_FILTER0* rule, PSECURITY_DESCRIPTOR, UINT64*) {
    if (rule->layerKey != expected || rule->subLayerKey != FWPM_SUBLAYER_UNIVERSAL ||
        rule->flags || rule->action.type != FWP_ACTION_BLOCK || rule->numFilterConditions != 2)
        return ERROR_INVALID_DATA;
    const auto& user = rule->filterCondition[0];
    const auto& flags = rule->filterCondition[1];
    if (user.fieldKey != FWPM_CONDITION_ALE_USER_ID || user.matchType != FWP_MATCH_EQUAL ||
        user.conditionValue.type != FWP_SECURITY_DESCRIPTOR_TYPE ||
        user.conditionValue.sd != &descriptor || flags.fieldKey != FWPM_CONDITION_FLAGS ||
        flags.matchType != FWP_MATCH_FLAGS_NONE_SET || flags.conditionValue.type != FWP_UINT32 ||
        flags.conditionValue.uint32 != FWP_CONDITION_FLAG_IS_LOOPBACK)
        return ERROR_INVALID_DATA;
    ++calls;
    return ERROR_ACCESS_DENIED;
}

int wmain() {
    for (const auto& layer : {FWPM_LAYER_ALE_AUTH_CONNECT_V4, FWPM_LAYER_ALE_AUTH_CONNECT_V6}) {
        expected = layer;
        UINT64 id = 0;
        if (install(nullptr, &descriptor, layer, &id, inspect) != ERROR_ACCESS_DENIED) return 1;
    }
    return calls == 2 ? 0 : 1;
}
