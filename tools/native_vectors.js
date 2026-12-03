// Independent synthetic vectors from Node/OpenSSL, not the APK's native code.
const crypto = require('crypto');
const fs = require('fs');
const order = 0x40000000000000000000292fe77e70c12a4234c33n;
const scalars = [(1n << 160n) + 0x123456789abcdefn,
                 (1n << 161n) + 0xabcdef0123456789n];
const be = n => Buffer.from(n.toString(16).padStart(42, '0'), 'hex');
const ecdh = n => { const e = crypto.createECDH('sect163r2'); e.setPrivateKey(be(n)); return e; };
const wire = point => Buffer.concat([
    Buffer.concat([Buffer.from(point.subarray(1, 22)).reverse(), Buffer.alloc(3)]),
    Buffer.concat([Buffer.from(point.subarray(22, 43)).reverse(), Buffer.alloc(3)])
]);
const keys = scalars.map(n => {
    const e = ecdh(n);
    return {private_le24:Buffer.concat([Buffer.from(be(n)).reverse(),Buffer.alloc(3)]).toString('hex'),
            public_le48:wire(e.getPublicKey(null, 'uncompressed')).toString('hex')};
});
const shared = ecdh((scalars[0] * scalars[1]) % order).getPublicKey(null, 'uncompressed');
const vectors = {provider:'Node/OpenSSL independent sect163r2',node:process.version,openssl:process.versions.openssl,
    keys, shared_le48:wire(shared).toString('hex'),
    ecdh_x_be21:ecdh(scalars[0]).computeSecret(ecdh(scalars[1]).getPublicKey()).toString('hex')};
fs.writeFileSync(process.argv[2], JSON.stringify(vectors,null,2)+'\n');
