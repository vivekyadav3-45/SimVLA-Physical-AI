"""Optional local, read-only OPC UA telemetry adapter for the simulated PLC.

Requires asyncua. Not a certified companion-spec implementation.
"""
import argparse
import asyncio
import json
import time
from pathlib import Path

async def serve(path,port):
    from asyncua import Server, ua
    server=Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://127.0.0.1:{port}/simvla/")
    server.set_server_name("SimVLA simulated workcell (telemetry only)")
    idx=await server.register_namespace("urn:simvla:industrial:simulation")
    obj=await server.nodes.objects.add_object(idx,"SimulatedWorkcell")
    fields={}
    for name,initial,typ in (("PLCState","NO_DATA",ua.VariantType.String),
            ("VerifiedParts",0,ua.VariantType.Int64),("AcceptedParts",0,ua.VariantType.Int64),
            ("RejectedParts",0,ua.VariantType.Int64),("TelemetryAgeSeconds",-1.,ua.VariantType.Double)):
        fields[name]=await obj.add_variable(idx,name,ua.Variant(initial,typ))
    print(f"Read-only local telemetry: opc.tcp://127.0.0.1:{port}/simvla/",flush=True)
    async with server:
        while True:
            try:
                d=json.loads(Path(path).read_text(encoding="utf-8"))
                age=max(0.,time.time()-float(d["timestamp_unix"]))
                state=str(d["state"]) if age<30 else "STALE"
                for key,v in (("PLCState",state),("VerifiedParts",int(d["processed"])),
                              ("AcceptedParts",int(d["accept"])),("RejectedParts",int(d["reject"])),
                              ("TelemetryAgeSeconds",float(age))):
                    await fields[key].write_value(v)
            except (OSError,ValueError,KeyError,TypeError):
                await fields["PLCState"].write_value("NO_DATA")
                await fields["TelemetryAgeSeconds"].write_value(-1.)
            await asyncio.sleep(.5)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--telemetry",type=Path,default=Path("reports/industrial_telemetry.json"))
    p.add_argument("--port",type=int,default=4840);args=p.parse_args()
    try:asyncio.run(serve(args.telemetry,args.port))
    except KeyboardInterrupt:pass
if __name__=="__main__":main()
