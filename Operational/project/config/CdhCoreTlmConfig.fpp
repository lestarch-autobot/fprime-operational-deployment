module CdhCore {

    @ Telemetry is downlinked as the packets of Operational/OperationalDeployment/Top/OperationalPackets.fppi
    instance tlmSend: Svc.TlmPacketizer base id CdhCoreConfig.BASE_ID + 0x06000 \
        queue size CdhCoreConfig.QueueSizes.tlmSend \
        stack size CdhCoreConfig.StackSizes.tlmSend \
        priority CdhCoreConfig.Priorities.tlmSend \
        cpu CdhCoreConfig.CpuAffinities.tlmSend \
    {
        phase Fpp.ToCpp.Phases.configComponents """
        // Start level: the greatest packet group, so every packet is sent
        CdhCore::tlmSend.setPacketList(
            Operational::OperationalDeployment_OperationalPacketsTlmPackets::packetList,
            Operational::OperationalDeployment_OperationalPacketsTlmPackets::omittedChannels,
            Svc::MAX_CONFIGURABLE_TLMPACKETIZER_GROUP
        );
        """
    }
}
