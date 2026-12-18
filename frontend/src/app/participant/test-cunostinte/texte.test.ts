import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";

// Plicul 282-A: textele ecranului omului, aprobate de Andrei (9 dec 06:06, [282-texte-ecran]),
// verificate pe amprentă (sha256, UTF-8), nu rescrise aici.
const AMPRENTE: Record<string, string> = {
  TO1: "8106a71fb62cfb139f8234963e7d62f73dec5425ef525ff532211623c5b94c7c",
  TO2: "c85ef3f6db22f5a94c70a5f27bd517cb56bcc790a6b4bef0a25e9b3d9a27d8fb",
  TO3: "c1a2b6f758612c397f22d263a6d4d85916e49dbda13d29f67cc46bcdf7374576",
  TO4: "ec936fc85f8788e964bf2857b66e338371ad64eac1f2b6dd455ee514f5621b6a",
  TO5: "5979391706bb412b4c8b41d0e15fa82991183615e8df7d7bf752726c30aaf654",
  TO6: "228172d67b1133fb8ee7d26ced266d63fc96fdb613b9230277864c34978adf63",
  TO7: "fe523e98ad72f20176708063b8d870e5ec3078f3fde471384e0210e5fd115466",
  TO8: "ba7507de9484cca6435936a501b0a77fce129726cf6a7c8e29c77399be351516",
  TO9: "f6620587c81be7d1ac20e9c6943dae91a2e59d8bc82d2dfdbe14000c551a9bdb",
  TO10: "e7e3af552c8d717547a5d66ee458fc4544f8e2bee615d2faf5fe0e6f645edc90",
  TO11: "f224d534abdc09e28e8f57453d673a247b716fae4b20938ce98b747fa57a65a0",
  TO12: "1758e77ce3d00bb6db5427eb8084906e37209757d308ca145335988e6640bda5",
  TO13: "fd37d5f33faa830e7aaea108e7de10b2e94c1e1a7575ca384e7234f7a767017a",
  TO14: "282b90294a0e92333c3f67a5cddbd99893e967beea726519f4826cbac5b83079",
  TO15: "f870e8cd7b23ec2362ad4b5af27b617789c75dbb148130cf258bb0a8f6230500",
  TO16: "4c5c834b5193201ad0583ba1bbb70975a7f244130897e2f761bc6fde109b2c0c",
  TO17: "53211d123ed946dc77bf368dc4248225b7a281689e9b758bf557769bb584e9aa",
  TO18: "e5bdc42586d67074705eb2cf006ed62b0c5207c4b3cdfd65280c00b731036c60",
  TO19: "712dabc184d444eb22f87aa8845d0b079f492e7086a5be4a5285fed355961e60",
  TO20: "43d3098298b6c977289100d20e77ff8d3274e4f7333e01fc200b5e88d7e7f541",
  TO21: "f41e66cf1ac21fc75a6b3920e508e96706aa555ef0bab0970eec9c530825f473",
  TO22: "fdef947c4dca9aa32453657956ee78a838a2711f1d843b011528a85e11a0b933",
  TO23: "2a1e70d8c1e01f6bd0c47acd626441173a6ac25f40bf283f94091fde43f240cb",
  TO24: "2e14e937c3a3e08123bac6cc1625b9994ce46828288b1a16bccbd623ac8d56a7",
  TO25: "a196ced823a9b403643e16665396f9ec883f2718bfdb5981d8f02c55e1c9547d",
  TO26: "ed86cafc9ed42ae4bcf8a7a7b77d0dbcfe5de56bf6e1208a23201854ba5b5d9e",
  TO27: "37dda01d3adda8ec61a08bfbd81adb54019578ed2e6df27e47dc612e8e2d90b2",
  TO28: "8f5b2595df8ed53a39dd9dc5c1f3966afc7d5697472568bc228cf88a2768dc3e",
  TO29: "4040cd07df6a8cf6494d3ebe75547031ba807380207d466efbcd53c0b52eca76",
  TO30: "6c2b431b8fba255312e2eac282081dc7dc1147605745aab3fd2d3b2938a69070",
  TO31: "c7a4cff2538330c426ca60757a2ad15204b3b1af97c4a5a57b382f0cab70e7b7",
  TO32: "09b78f8413ebd3a309eca3003dbd8025ae7ab163592d00e76a5349e8b9b94d2a",
};

const sha = (t: string) => createHash("sha256").update(t, "utf8").digest("hex");

describe("textele testului de cunoștințe (omul)", () => {
  it("au exact cheile aprobate și amprentele lor", async () => {
    const { TEXTE } = await import("./texte");
    expect(Object.keys(TEXTE).sort()).toEqual(Object.keys(AMPRENTE).sort());
    for (const [cheie, amprenta] of Object.entries(AMPRENTE)) {
      expect(sha(TEXTE[cheie as keyof typeof TEXTE]), cheie).toBe(amprenta);
    }
  });

  it("umple doar ce e între acolade, fără să schimbe restul", async () => {
    const { TEXTE, umple } = await import("./texte");
    expect(umple(TEXTE.TO10, { x: 14, n: 20 })).toBe("Ai răspuns corect la 14 din 20.");
    expect(umple(TEXTE.TO5, { zi: "12 ianuarie", ora: "09:00" })).toBe("Se închide pe 12 ianuarie, la 09:00.");
    expect(umple(TEXTE.TO18, { i: 3, n: 20 })).toBe("Întrebarea 3 din 20");
    expect(TEXTE.TO10).toBe("Ai răspuns corect la {x} din {n}.");
  });
});
