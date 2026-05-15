# Integrace post-kvantové kryptografie do protokolu Bitcoin

## Abstrakt

Tato práce analyzuje současný kryptografický návrh protokolu Bitcoin a zkoumá možnosti integrace post-kvantových podpisových schémat do jeho konsenzuálních a aplikačních vrstev. Nejprve je rozebrán stávající model autorizace transakcí založený na ECDSA a Schnorrových podpisech, včetně role skriptového jazyka, witness dat a pravidel validace transakcí v Bitcoin Core. Na tomto základě jsou navrženy dva odlišné integrační modely. První model reprezentuje konsenzus narušující přístup založený na přímém zavedení nové validační logiky do skriptového interpretru. Druhý model vychází z hybridního SegWit-orientovaného návrhu, v němž je post-kvantový veřejný klíč a podpis navázán na Taproot-like výstup pomocí nového witness formátu a společného sighashe.

Součástí práce je také experimentální implementace obou přístupů. První prototyp využívá knihovnu liboqs a demonstruje ověření Dilithium podpisu prostřednictvím vlastního opkódu a P2WSH konstrukce. Druhý prototyp představuje pokročilejší výzkumnou větev, která zavádí experimentální witness verzi 2, stabilní registry post-kvantových algoritmů, peněženkové RPC rozhraní, PSBT integraci a automatizované testy. Experimentální vyhodnocení ukazuje, že hlavní překážkou nasazení není pouze latence kryptografického ověření, ale především výrazný nárůst witness dat a tím i blokového prostoru. Ze zkoumaných schémat poskytují Dilithium2, Falcon-512 a MAYO-1 relativně přijatelnou validační režii, avšak i tak znamenají několikanásobný až řádový nárůst hmotnosti transakce oproti Taprootu. Naopak SPHINCS+ je z hlediska blokové kapacity v základní podobě pro Bitcoin prakticky nevyhovující.

Práce dochází k závěru, že nejrealističtější cestou pro Bitcoin není okamžitý přechod na čistě post-kvantový podpisový model, ale dlouhodobá hybridní migrace. Ta musí zachovat možnost inkrementální aktivace, omezit nároky na blokový prostor, explicitně ocenit validační náklady a nabídnout proveditelnou strategii migrace peněženek, adres a infrastruktury.

## Klíčová slova

Bitcoin, post-kvantová kryptografie, SegWit, Taproot, Schnorr, ECDSA, Dilithium, liboqs, soft fork, hard fork

## Abstract

This thesis analyzes the current cryptographic design of Bitcoin and investigates possible ways of integrating post-quantum signature schemes into the protocol. It first examines the existing transaction authorization model based on ECDSA and Schnorr signatures, including the role of Script, witness data, and transaction validation rules in Bitcoin Core. Based on this analysis, two integration models with different consensus implications are proposed. The first model represents a consensus-breaking approach that introduces new validation logic directly into the script interpreter. The second model is a hybrid SegWit-oriented design in which a post-quantum public key and signature are bound to a Taproot-like output through a new witness format and a shared sighash.

The thesis also includes experimental implementations of both approaches. The first prototype uses liboqs and demonstrates Dilithium signature verification through a custom opcode and a P2WSH construction. The second prototype is a more advanced research branch introducing an experimental witness version 2, a stable registry of post-quantum suites, wallet RPC support, PSBT integration, and automated tests. The experimental evaluation shows that the main deployment obstacle is not only verification latency, but especially the increase in witness size and therefore in block-space consumption. Among the evaluated schemes, Dilithium2, Falcon-512, and MAYO-1 show relatively acceptable validation overhead, but they still cause multi-fold to order-of-magnitude transaction weight growth compared to Taproot. By contrast, SPHINCS+ appears impractical for Bitcoin in its baseline form due to its extreme on-chain footprint.

The thesis concludes that the most realistic path for Bitcoin is not an immediate migration to a purely post-quantum signature model, but rather a long-term hybrid transition. Such a path must preserve incremental activation, control block-space usage, price validation costs explicitly, and provide a feasible migration strategy for wallets, addresses, and ecosystem infrastructure.

## 1 Úvod

Bitcoin byl od svého vzniku navržen jako systém, jehož bezpečnost stojí na kombinaci hashovacích funkcí, eliptických křivek a ekonomického konsenzu. V oblasti autorizace transakcí se historicky opírá o ECDSA nad křivkou secp256k1 a od aktivace Taprootu také o Schnorrovy podpisy podle BIP340. Tento návrh je v klasickém výpočetním modelu dobře prověřený, avšak v prostředí existence dostatečně silného kvantového počítače by byl zásadně oslaben zejména v části založené na diskrétním logaritmu. To otevírá otázku, zda je možné Bitcoin rozšířit o post-kvantové podpisy, aniž by se přitom narušily jeho klíčové vlastnosti: decentralizovaná validace, omezený blokový prostor, ekonomická kompatibilita a velmi konzervativní přístup ke změnám konsenzu.

Cílem této práce není navrhnout produkčně připravenou změnu pro mainnet. Cílem je systematicky porovnat několik architektonických možností a ověřit jejich proveditelnost na výzkumných prototypech. Důraz je proto kladen na tři vrstvy problému. První vrstvu tvoří přesné pochopení stávajícího podpisového a validačního modelu Bitcoinu. Druhá vrstva zahrnuje srovnání mechanismů protokolových upgradů, zejména rozdílu mezi soft forkem a hard forkem. Třetí vrstva spočívá ve vytvoření a vyhodnocení experimentálních implementací, které umožní oddělit teoreticky elegantní návrhy od návrhů, jež jsou v praxi příliš drahé z hlediska výpočtu nebo blokového prostoru.

Práce vychází ze dvou experimentálních větví, které vznikly během řešení. První, uložená ve složce `first_attempt`, představuje raný prototyp přímé integrace Dilithia do skriptového interpretru. Druhá je obsažena v hlavním stromu repozitáře a reprezentuje podstatně strukturovanější experimentální fork s hybridním witness modelem, registry kryptografických sad, podporou v peněžence a benchmarkovací pipeline. Právě srovnání těchto dvou přístupů ukazuje, že problém zavedení post-kvantové kryptografie do Bitcoinu není pouze kryptografický, ale především architektonický.

### 1.1 Výzkumné otázky a metodika

Práce odpovídá na tři hlavní výzkumné otázky. První otázka zní, které části současného podpisového modelu Bitcoinu jsou z hlediska kvantové hrozby nejcitlivější a jak jsou realizovány v současném Bitcoin Core. Druhá otázka zní, jaké architektonické důsledky má volba mezi hard-forkovým a soft-forkovým způsobem integrace. Třetí otázka zní, zda lze navržené modely doložit experimentální implementací, která pokryje nejen samotnou verifikaci podpisu, ale také adresaci, peněženku, tvorbu transakcí a základní testování.

Metodicky práce kombinuje čtyři postupy. Nejprve provádí analýzu literatury a stávajících bitcoinových standardů, zejména BIP141, BIP340, BIP341 a BIP350. Následně provádí architektonickou analýzu zdrojového kódu a validační logiky v experimentální větvi Bitcoin Core. Třetím krokem je návrh a implementace dvou prototypů s odlišnými konsenzuálními vlastnostmi. Čtvrtý krok tvoří experimentální evaluace pomocí automatizovaných testů a benchmarků zaměřených na validační latenci, velikost witness dat a dopad na blokovou kapacitu.

## 2 Současný kryptografický model Bitcoinu

### 2.1 UTXO, Script a autorizace výdajů

Bitcoin používá model UTXO, v němž každá transakce spotřebovává existující nevydané výstupy a vytváří nové. Každý výstup obsahuje částku a uzamykací podmínku, která určuje, za jakých okolností může být v budoucnu utracen. Tato podmínka je reprezentována skriptem nebo witness programem. Validace transakce proto neznamená pouze kontrolu podpisu, ale celé posloupnosti pravidel: existence vstupních UTXO, formální správnost transakce, limity velikosti a nakonec úspěšné vyhodnocení podmínky pro každý vstup.

V historickém modelu se odemykací data přenášela přímo v `scriptSig`, zatímco SegWit zavedl oddělenou witness vrstvu. Tím se změnila jak serializace transakcí, tak jejich ekonomické oceňování. Pro účely této práce je zásadní, že SegWit vytvořil nový rozšiřitelný rámec pro budoucí významy witness verzí a zároveň oddělil validační data od části transakce, která určuje její účinky. To je přesně vlastnost, která z pohledu integrace post-kvantových podpisů otevírá prostor pro návrhy s různými dopady na kompatibilitu.

### 2.2 ECDSA v legacy a SegWit v0 výstupech

Původní Bitcoin používal ECDSA nad křivkou secp256k1. V klasických P2PKH nebo P2SH konstrukcích je podpis ověřován proti veřejnému klíči zveřejněnému při utrácení. To znamená, že ve chvíli utrácení je na řetězu odhalen materiál, jehož bezpečnost stojí na obtížnosti problému diskrétního logaritmu. V přítomnosti dostatečně silného kvantového protivníka by tento předpoklad přestal platit.

Přechod na SegWit v0 nezměnil kryptografický základ podpisu, ale změnil jeho umístění a způsob, jakým se započítává do transakční hmotnosti. Pro post-kvantové návrhy je to důležité proto, že witness data jsou zpoplatňována výhodněji než ne-witness část, takže právě witness se přirozeně nabízí jako místo pro uložení větších PQ podpisů.

### 2.3 Schnorr a Taproot

Taproot a BIP340 přinesly do Bitcoinu Schnorrovy podpisy nad stejnou křivkou secp256k1. Oproti ECDSA nabízejí jednodušší algebraickou strukturu, standardizovaný 64bytový formát a lepší vlastnosti pro agregaci a konstrukci pokročilých podpisových schémat. BIP341 současně definoval witness verzi 1 a nový model Taproot výstupů, kde se uzamykací podmínka reprezentuje 32bytovým x-only klíčem a případný další skriptový strom se do něj váže tweakem.

Pro tuto práci je Taproot důležitý ve dvou směrech. Za prvé představuje moderní referenční bod pro efektivní bitcoinový podpisový model. Za druhé nabízí konstrukční vzor, jak svázat další kryptografická data s on-chain klíčem bez toho, aby bylo nutné vše explicitně publikovat už při vytvoření výstupu. Právě tento princip byl využit v hybridním prototypu, kde je post-kvantový veřejný klíč nejprve zkomitován do 32bytové hodnoty a teprve poté navázán na výstupní witness program.

Taproot zároveň ukazuje, jak důležitá je v Bitcoinu schopnost převést složitější interní logiku do kompaktního on-chain tvaru. Uživatel navenek pracuje s jednoduchou 32bytovou adresací a až při utrácení odhaluje takovou část skriptové nebo podpisové struktury, která je pro daný spend skutečně relevantní. Tato vlastnost je z pohledu post-kvantových schémat cenná, protože jejich veřejné klíče a podpisy bývají výrazně větší než jejich klasické ekvivalenty. Jakmile se podaří část informace přesunout z funding fáze do spend fáze nebo ji zkomitovat do fixní délky, stává se návrh ekonomicky i architektonicky o něco životaschopnější.

Zároveň je však nutné zdůraznit, že Taproot není pouze formát adresy. Je to celý validační model zahrnující x-only veřejné klíče, paritu tweaku, specifickou podobu sighashe a pravidla pro witness stack. Pokus o integraci post-kvantového podpisu, který by chtěl těžit z „Taproot-like“ vlastností, proto musí respektovat více než jen podobný vzhled výstupu. Musí navázat i na způsob, jakým Bitcoin Core připravuje data pro podpis, jak ukládá witness a jak interpretr rozlišuje mezi forward-compatible witness programy a skutečně aktivními významy.

### 2.4 Transakční validace v Bitcoin Core

V Bitcoin Core probíhá validace podpisových podmínek ve více vrstvách. Základní vrstvu tvoří konsenzus, který rozhoduje, zda je blok a jeho transakce platná. Nad ní existuje policy vrstva, která určuje, co uzel přijme do mempoolu jako standardní transakci. Aplikace v peněžence pak řeší generování adres, sestavení transakcí, vytváření sighashe, podepisování a případně PSBT workflow.

Toto rozdělení je pro post-kvantovou integraci zásadní. Nestačí umět technicky ověřit nový podpis. Je třeba také určit, jaké budou limity velikosti witnessu, kdy budou nové výstupy relayovatelné, jak se budou aktivovat pravidla v konsenzu a jak peněženka uloží a znovu načte metadata potřebná k utrácení. Právě zde selhávají zjednodušené návrhy, které se soustředí pouze na samotné kryptografické ověření.

### 2.5 Relevantní konsenzuální a policy pravidla

Pro navrhování post-kvantových rozšíření jsou důležité zejména čtyři skupiny pravidel. První skupinu tvoří pravidla pro serializaci a tvar podpisů. U historického ECDSA byly postupně zavedeny restrikce typu DER normalizace, zatímco u Schnorrova modelu je formát od počátku jednodušší a pevněji definovaný. Druhou skupinu tvoří sighash pravidla, protože jakýkoli nový podpisový systém musí mít přesně vymezeno, nad jakou zprávou se počítá.

Třetí skupinou jsou pravidla witness verzí a jejich forward compatibility. Právě tato oblast je klíčová pro soft-forkově orientované návrhy, neboť dovoluje definovat nový význam witness programu tak, aby starší uzly zůstaly schopné síť sledovat, byť bez plného porozumění novým validačním podmínkám. Čtvrtou skupinou jsou policy pravidla mempoolu. Ta sice nejsou konsenzem, ale v praxi rozhodují o tom, zda je nový typ transakce použitelný bez přímé spolupráce těžaře.

Je vhodné připomenout, že Bitcoin má dlouhou historii oddělování konsenzu a policy. Mnoho pravidel, která dnes uživatelé vnímají jako „bitcoinová pravidla“, bylo nejprve zavedeno jen jako policy filtry a teprve později se stala součástí širšího očekávání ekosystému. To je relevantní i pro post-kvantové návrhy. Než bude možné uvažovat o konsenzuální aktivaci nového typu witnessu, je třeba mít jasno v tom, jak budou relay uzly oceňovat drahá ověření, jaké witness velikosti ještě mají být standardní a jak budou transakce s post-kvantovým witness daty interagovat s existujícími limity mempoolu.

### 2.6 Sighash a význam sdílené podepisované zprávy

U klasických podpisových schémat v Bitcoinu neexistuje pouze otázka „jak podpis ověřit“, ale i otázka „co přesně se podepisuje“. Bitcoin historicky používá několik variant sighashe a jejich přesná definice je důležitá pro bezpečnost i interoperabilitu. Zvlášť od SegWit a Taprootu jsou detaily konstrukce podpisové zprávy zásadní, protože odstraňují starší problematické vlastnosti a zajišťují, že podepisovaná data odpovídají tomu, co má uživatel skutečně autorizovat.

Pro post-kvantové rozšíření je proto velmi důležité, zda nový podpis používá zcela vlastní message format, nebo zda znovu využívá existující bitcoinový sighash. Vlastní message format může být kryptograficky čistší, ale komplikuje integraci do peněženek, hardwarových signerů, PSBT i validačního kódu. Naopak znovupoužití Taproot sighashe, jak to dělá hybridní prototyp, zjednodušuje integraci napříč vrstvami systému. Peněženka nemusí vytvářet dvě nesouvisející podepisované reprezentace transakce. Oba podpisy autorizují stejný objekt a liší se jen podpisovým algoritmem.

Tento detail má i bezpečnostní rozměr. Pokud by secp256k1 podpis a post-kvantový podpis podepisovaly různé zprávy, vznikl by prostor pro nesoulad mezi tím, co vidí klasická a post-kvantová vrstva autorizace. Hybridní návrh se proto snaží minimalizovat konstrukční rozdíly a místo toho zavádí novou hodnotu zejména v tom, že dvě kryptografické rodiny potvrzují totéž utracení.

### 2.7 Typy výstupů a míra expozice veřejného klíče

Ne všechny bitcoiny jsou z hlediska kvantového protivníka vystaveny stejně. U výstupů typu P2PK byl veřejný klíč zveřejněn už při vytvoření výstupu. U P2PKH je veřejný klíč skrytý za hashí a zveřejní se až při utrácení. P2SH a jeho variace skrývají celou skriptovou strukturu do okamžiku spendu. SegWit v0 i Taproot pak dále mění způsob, jakým jsou podpisová data a některé části autorizace zveřejňovány.

Tato skutečnost komplikuje jakoukoli zkratku ve stylu „Bitcoin je nebo není kvantově zranitelný“. Správnější je říci, že různé části UTXO množiny mají různý profil expozice. Z hlediska migrace to znamená, že protokol může potřebovat více než jednu cestu. Jedna cesta se týká nově vytvářených výstupů, kde lze zavést nový typ adresy nebo witnessu. Druhá cesta se týká starších výstupů, které bylo možné nebo nutné preventivně přesunout dříve, než se veřejný klíč stane zranitelným cílem.

V tom je silná motivace pro hybridní návrhy. Pokud nový typ výstupu dovolí uživatelům přesouvat prostředky do formy, která je alespoň částečně připravená na post-kvantový svět, může být migrace postupná a nemusí čekat na okamžik, kdy kvantová hrozba přestane být hypotetická. Na druhou stranu to neřeší vše. Starší výstupy, ztracené klíče a provozní zvyklosti burz nebo custodial služeb vytvářejí dodatečná rizika, která žádný čistě kryptografický návrh sám neeliminuje.

### 2.8 Validační tok transakce v Bitcoin Core

Aby bylo možné dobře posoudit, kam v Bitcoin Core post-kvantový návrh zapadá, je užitečné stručně popsat typický validační tok transakce. Po přijetí transakce uzel nejprve provádí základní syntaktické a strukturální kontroly: platnost serializace, neprázdnost vstupů a výstupů, nezáporné hodnoty a nepřekročení celkové peněžní zásoby. Následuje kontrola duplicitních vstupů a pravidel coinbase transakcí. Teprve poté se přechází k tomu, zda lze pro vstupy nalézt odpovídající UTXO a zda jsou splněny podmínky jejich utracení.

V této druhé fázi se uplatňuje jak consensus engine, tak mempool policy. Pro každý vstup je třeba znát předchozí výstup, jeho částku a uzamykací podmínku. Podle typu výstupu je následně zvolen vhodný validační režim. U starších script-based výstupů jde o kombinaci `scriptSig` a `scriptPubKey`, u SegWit výstupů vstupuje do hry witness a odpovídající sighash pravidla, u Taprootu navíc odlišujeme key-path a script-path. Z hlediska implementace se tyto režimy sbíhají v interpretru a v pomocných datech předpočítaných pro podpis.

Tento tok je důležitý proto, že ukazuje, kde přesně se může objevit post-kvantové rozšíření. Může být zavedeno jako zcela nová validační větev na úrovni interpretru, nebo jako specializovaný případ určité witness verze. Druhá možnost je v moderním Bitcoinu přirozenější, protože zachovává většinu okolní infrastruktury. Interpreter pak pouze dostane nový dobře ohraničený případ, místo aby musel řešit obecné nové skriptové primitivum.

Validační tok také ukazuje, že podpisová logika není izolovaná. Pro výpočet sighashe je třeba mít k dispozici kontext transakce, v některých případech i částky předchozích výstupů a předpočítaná pomocná data. Návrh, který by chtěl zavést zcela odlišný model podpisové zprávy, by tak nezasáhl jen samotný podpis, ale i širší infrastrukturu kolem předpočítaných dat a checkerů. To je další argument pro znovupoužití Taproot sighashe v hybridním modelu.

Je také užitečné rozlišit mezi validací v bloku a validací v mempoolu. V bloku je rozhodující konsenzus. V mempoolu vstupují navíc do hry standardness pravidla, limity velikosti, ekonomická kritéria a někdy i obranné mechanismy proti DoS. Post-kvantové transakce jsou přesně typ operace, u níž se tato hranice ukazuje jako důležitá. Může být poměrně snadné definovat, kdy je určitý spend konsenzuálně validní, ale mnohem obtížnější určit, kdy je rozumné jej relayovat jako standardní transakci v otevřené síti.

Pro diplomovou práci je tento detail důležitý i metodicky. Pokud by experiment měřil pouze konsenzuální úspěch jedné transakce, ignoroval by praktický rozměr použitelnosti. Tím, že současná experimentální větev rozlišuje aktivační flagy, policy gating a wallet workflow, přibližuje se mnohem více skutečné architektuře Bitcoinu.

## 3 Motivace pro post-kvantovou migraci

Kvantová hrozba pro Bitcoin bývá často popisována zjednodušeně. Ne každý bitcoinový výstup je okamžitě zranitelný a ne všechny části protokolu jsou dotčeny stejným způsobem. Hashovací funkce SHA-256 a RIPEMD-160 by v kvantovém modelu utrpěly méně dramatické oslabení než podpisy založené na eliptických křivkách. Kritickou částí jsou zejména případy, kdy je veřejný klíč odhalen dříve, než je transakce definitivně potvrzena, případně starší výstupy, které již veřejný klíč zveřejnily.

Praktická migrace proto musí řešit dvě odlišné otázky. První zní, jak navrhnout nový typ výstupu nebo witnessu, který umožní post-kvantové nebo hybridní autorizace. Druhá zní, jak migrovat existující ekosystém bez destruktivního zásahu do infrastruktury, peněženek, burz a politik těžařů. Z čistě kryptografického hlediska by bylo nejjednodušší nahradit secp256k1 jiným podpisovým schématem. Z hlediska Bitcoinu jako socio-technického systému je to však spíše ta méně důležitá část problému.

V této práci proto není post-kvantová bezpečnost chápána absolutně, ale jako návrhové spektrum. Na jednom konci stojí čistě post-kvantový podpisový model, který odstraňuje závislost na secp256k1, ale vyžaduje hluboké změny konsenzu a infrastruktury. Na druhém konci stojí hybridní model, v němž klasický podpis slouží jako kompatibilní kotevní mechanismus a post-kvantový podpis jako další nezávislá autorizační podmínka. Právě druhý přístup je pro Bitcoin architektonicky realističtější.

### 3.1 Hrozbový model

Pro seriózní úvahu o post-kvantové migraci je nutné výslovně formulovat hrozbový model. V této práci se předpokládá protivník, který v určitém časovém horizontu získá schopnost prakticky řešit problém diskrétního logaritmu na secp256k1 v čase relevantním pro útok na bitcoinové transakce. Tím se stává nebezpečným zejména scénář, v němž je veřejný klíč zveřejněn a mezi zveřejněním a definitivním potvrzením existuje dostatečně dlouhé okno pro výpočet odpovídajícího soukromého klíče nebo pro jinou formu zneužití.

Neuvažuje se zde protivník, který by okamžitě lámal všechny hashovací funkce nebo plně narušil proof-of-work. Takový model by znamenal problém mnohem širší než jen autorizaci výdajů a vyžadoval by zcela odlišnou diskusi. Zaměření práce je užší: analyzuje otázku, jak posílit podpisovou vrstvu Bitcoinu proti kvantovému zrychlení útoků na eliptické křivky.

Je také nutné rozlišit mezi dlouhodobou a okamžitou hrozbou. Pokud kvantové počítače zůstanou dlouho nepraktické, je tlak na migraci nižší a Bitcoin si může dovolit velmi konzervativní, postupný přechod. Pokud by se ale objevil rychlejší technologický průlom, mohl by být tlak na zavedení nouzových nebo dočasně kompromisních řešení výrazně vyšší. I proto má smysl zkoumat architektury v předstihu.

### 3.2 Proč nestačí pouze přesouvat mince

Častý intuitivní argument zní, že post-kvantový problém lze řešit prostě tím, že uživatelé včas přesunou své prostředky na nové adresy. Tato úvaha je však nedostatečná. Za prvé předpokládá, že uživatelé mají stále přístup ke svým klíčům a aktivně své prostředky spravují. Za druhé neřeší ztracené, dlouhodobě neaktivní nebo institucionálně spravované prostředky, kde může být migrační proces pomalý. Za třetí nepomáhá s tím, že i nové adresy musí být v nějakém okamžiku utraceny, a tedy nakonec rovněž potřebují kryptografický model odolný vůči kvantovému protivníkovi.

Přesun prostředků je proto nanejvýš provozní mitigace. Může snížit expozici některých existujících UTXO, ale nenahrazuje potřebu nového podpisového modelu. Je navíc vhodný jen tehdy, pokud nově vznikající výstupy nabízejí lepší bezpečnostní profil než ty staré. A právě zde se otevírá prostor pro návrh nových witness nebo adresních konstrukcí.

### 3.3 Požadavky na realistickou migraci

Z dosavadní analýzy vyplývá několik základních požadavků, které by měl splňovat realistický bitcoinový návrh pro post-kvantovou migraci. Prvním požadavkem je zachování decentralizované validace. Návrh nesmí předpokládat žádný centrální registr klíčů, autoritativní převod starých mincí ani důvěryhodnou třetí stranu, která by rozhodovala o správné podobě nových podpisů.

Druhým požadavkem je omezení dopadu na blokový prostor. Bitcoin je systém, jehož bezpečnost a decentralizace do značné míry souvisejí s tím, že plná validace zůstává dostupná i na relativně běžném hardwaru. Podpisový model, který by dramaticky zvýšil velikost transakcí nebo bloků, by mohl být z kryptografického hlediska správný, ale ekonomicky a síťově neudržitelný.

Třetím požadavkem je migrační proveditelnost. Nový návrh by měl mít jasnou adresní reprezentaci, implementovatelnou podporu v peněženkách a rozumnou cestu pro burzy, custody služby a další infrastrukturu. Čtvrtým požadavkem je specifikovaná aktivace. Nestačí mít funkční kód. Je třeba vědět, za jakých podmínek a v jaké vrstvě se nové pravidlo stane závazným.

Pátým požadavkem je kryptografická explicitnost. Pokud je použit hybridní model, musí být jasně definováno, které části autorizace zajišťuje klasická kryptografie a které post-kvantová. Nejasná nebo implicitní vazba mezi oběma vrstvami by zvyšovala riziko implementačních chyb i špatné interpretace bezpečnostních vlastností.

### 3.4 Požadavky z pohledu jednotlivých aktérů

Realistická migrace musí být posuzována i z pohledu různých aktérů bitcoinového ekosystému. Pro běžného uživatele je nejdůležitější jednoduchost adres a důvěryhodnost peněženky. Uživatel obvykle nechce rozumět tomu, zda je výstup hybridní nebo čistě klasický. Chce pouze vědět, zda jsou jeho prostředky bezpečnější a zda je stále dokáže standardně přijmout i utratit.

Pro provozovatele plného uzlu je klíčová nákladovost validace a udržení decentralizované dostupnosti plné verifikace. Pokud by post-kvantový návrh výrazně zvýšil CPU nebo RAM nároky uzlu, mohl by oslabit decentralizaci i v případě, že by byl kryptograficky správný. Pro těžaře a pooly je pak důležité, jak se nový typ transakcí projeví v block template selection, v odhadování fee a v celkové propustnosti bloků.

Burzy a custody řešení mají zase jiné priority. Potřebují stabilní adresní formát, auditovatelná wallet data, možnost oddělit signing a broadcast a kompatibilitu s interními bezpečnostními procesy. Proto je pro ně architektonicky přitažlivější návrh, který lze integrovat přes PSBT a wallet metadata, než návrh vyžadující ručně sestavované witness skripty.

Tento stakeholder pohled posiluje závěr práce, že čistě hard-forkově orientovaný model je sice užitečný jako experiment, ale migraci Bitcoinu pravděpodobně nepovede. Hlavní bariéra není jen technická, ale koordinační a provozní.

## 4 Mechanismy upgradu protokolu

### 4.1 Hard fork

Hard fork zavádí pravidla, která rozšiřují množinu bloků nebo transakcí považovaných za validní. Uzly, které neupgradují, mohou takové bloky odmítat. Z hlediska integrace post-kvantové kryptografie je hard fork atraktivní tím, že dává návrháři maximální volnost. Lze zavést nové typy podpisů, nové opkódy, odlišná pravidla oceňování validačních nákladů nebo zcela nové transakční struktury. Cena za tuto volnost je však mimořádně vysoká: vyžaduje koordinovaný přechod celé ekonomiky a nese riziko dlouhodobého rozštěpení sítě.

### 4.2 Soft fork

Soft fork naopak zavádí restriktivnější pravidla nad tím, co starší uzly už dnes považují za validní. V prostředí Bitcoinu je tento přístup historicky preferovaný, protože umožňuje inkrementální aktivaci bez povinného současného upgradu všech účastníků. SegWit a Taproot ukázaly, že nové witness významy lze do protokolu přidávat právě tímto způsobem. V kontextu post-kvantových podpisů je soft fork přitažlivý především tehdy, pokud je možné nový mechanismus formulovat jako zpřísnění existujícího rámce witness programů.

### 4.3 Důsledky pro PQC integraci

Volba mezi hard forkem a soft forkem neovlivňuje pouze aktivaci. Ovlivňuje i samotnou architekturu návrhu. Hard fork dovoluje přímou integraci čistě post-kvantových podpisů a odstranění klasické křivkové závislosti. Soft fork naopak přirozeně vede k hybridním konstrukcím, které využívají stávající adresní a validační idiomy Bitcoinu, například witness verze, Bech32m adresy, Taproot-like tweak nebo PSBT rozšíření.

Z tohoto důvodu nejsou hard fork a soft fork v této práci chápány jen jako dva způsoby zavedení stejného návrhu. Jde o dvě odlišné architektonické filozofie. Hard fork maximalizuje kryptografickou čistotu. Soft fork maximalizuje migrační proveditelnost.

### 4.4 Aktivační mechanismy v praxi Bitcoinu

V praxi se o bitcoinových upgradech neuvažuje pouze binárně jako o hard forku nebo soft forku. Důležitá je i konkrétní aktivační metoda. Historicky se používaly různé mechanismy včetně miner signalingu přes version bits, uživatelsky vynucovaných přístupů, nebo později takzvaných buried deployments, kdy je po určité době pravidlo považováno za historicky aktivní a již se nevyhodnocuje přes původní signalizační logiku. Z hlediska výzkumného prototypu je důležité, že i experimentální PQC větev používá samostatnou aktivační bránu v regtestu, což dovoluje oddělit implementační existenci kódu od okamžiku, kdy se stane závaznou součástí validace.

Takové oddělení je mimořádně užitečné. Umožňuje testovat adresní a peněženkové workflow ještě před aktivací, sledovat chování mempoolu před a po změně a jasně demonstrovat, že wallet podpora sama o sobě nezakládá konsenzuální platnost. Právě tato disciplína v návrhu odlišuje výzkumnou větev od hrubšího PoC, kde se často smísí prototypové „funguje mi podpis“ s reálným tvrzením „mám návrh vhodný pro síťovou aktivaci“.

### 4.5 Proč jsou soft-forkové návrhy v Bitcoinu preferované

Bitcoin je mimořádně konzervativní v otázce změn konsenzu. Důvodem není pouze technická opatrnost, ale i skutečnost, že konsenzuální změna se dotýká ekonomiky systému, důvěry v jeho předvídatelnost a sociální koordinace mezi uzly, vývojáři, těžaři a podniky. Soft fork je v tomto prostředí preferovaný proto, že v principu zachovává kompatibilitu s uzly, které neupgradují. I když takové uzly nerozumějí novému významu, stále obvykle neselžou způsobem, který by vedl k okamžitému rozštěpení sítě.

Pro post-kvantové návrhy je to zvlášť důležité. Přechod na novou kryptografickou primitivu je už sám o sobě velmi citlivý a kontroverzní. Pokud by byl spojen ještě s nutností koordinovat tvrdé rozdělení sítě, politická proveditelnost by byla nízká. Proto má smysl preferovat návrhy, které se co nejvíce vejdou do stávající logiky witness programů, nových adres a restriktivnější validace.

### 4.6 Architektonické důsledky pro adresy, peněženky a infrastrukturu

Způsob upgradu přímo určuje i to, jak složitá bude podpora v peněženkách a infrastruktuře. Hard-forkový návrh může přinést kryptograficky čistší model, ale často vyžaduje zcela nové formáty adres, novou logiku dekódování výstupů a potenciálně i zásadně jiné předpoklady v knihovnách nebo hardware wallet zařízeních. Naopak soft-forkově orientovaný návrh může využít již známé mechanizmy, jako je Bech32m pro witness verze vyšší než 0, PSBT rozšíření a podobnou logiku tvorby transakce jako u Taprootu.

To je klíčové i z hlediska lidského faktoru. Uživatelé, provozovatelé uzlů i vývojáři wallet software jsou zvyklí na určité abstrakce. Návrh, který je respektuje, má vyšší šanci na adopci než návrh, který by vyžadoval zásadní změnu mentálního modelu celé ekosystémové vrstvy.

### 4.7 Upgrade jako časový proces, nikoli jednorázová událost

V technických diskusích se o upgradech často mluví, jako by šlo o jednorázový okamžik aktivace. Ve skutečnosti jde v Bitcoinu téměř vždy o delší proces. Nejprve vzniká koncept a jeho experimentální implementace. Poté následuje fáze formální specifikace, veřejné kritiky a testovacích vektorů. Teprve následně přichází diskuse o aktivační metodě a o tom, zda je ekosystém vůbec připraven novou změnu převzít. A i po aktivaci obvykle ještě dlouho koexistují starší a novější typy výstupů.

Tato perspektiva je pro post-kvantovou migraci mimořádně důležitá. Pokud by byl problém kvantové hrozby vnímán jen jako budoucí „přepnutí“ z jedné kryptografie na druhou, podcenila by se dlouhá přípravná fáze potřebná k tomu, aby byly peněženky, uzly, testovací infrastruktura i standardizační proces na takovou změnu připraveny. Právě proto má smysl experimentovat s návrhy už dnes, i když nejsou určeny k okamžitému nasazení.

Zároveň to znamená, že kritériem úspěchu diplomové práce není navrhnout finální aktivaci, ale navrhnout architekturu, která by takový dlouhý proces vůbec mohla přežít. Návrh musí být dostatečně jasný, aby se dal analyzovat, dostatečně implementovaný, aby se dal měřit, a dostatečně modulární, aby se dal v budoucnu měnit bez kompletního přepsání.

## 5 Návrh integračních modelů

### 5.1 Model A: přímá integrace PQC do skriptového interpretru

První model vychází z myšlenky, že post-kvantový podpis se stane přímo novou konsenzuální primitivou. Ve zjednodušené podobě může být reprezentován novým opkódem, který ze zásobníku přečte zprávu, veřejný klíč a podpis, provede jejich rekonstrukci a předá je knihovně implementující dané schéma. Tento přístup je koncepčně blízký klasickému rozšíření skriptového jazyka.

Architektonicky jde o přístup s jasně hard-forkovými vlastnostmi. Pokud by nový typ autorizace měl být použit bez klasického bitcoinového podpisu a bez již existující forward-compatible obálky, je třeba explicitně změnit význam vyhodnocování skriptu. Výhodou je jednoduchost modelu. Verifikátor přímo vyhodnocuje post-kvantový podpis a není třeba udržovat paralelní secp256k1 kotevní mechanismus. Nevýhodou je velmi slabá kompatibilita s existujícími adresami, peněženkami a validačními zvyklostmi.

Tento model je vhodný jako experimentální laboratoř. Umožňuje rychle ověřit, zda je dané schéma technicky možné zapojit do Bitcoin Core, jaké má rozměry veřejných klíčů a podpisů a jaké problémy vznikají při serializaci větších witness položek. Pro reálnou migraci je však příliš hrubý.

Z hlediska formátu utrácení lze tento model chápat jako rozšíření tradiční skriptové abstrakce. Odemykací data se skládají ze samotného podpisu, veřejného klíče, případně pomocných parametrů, jako je počet chunků, a ze skriptu, který ví, jak tato data zrekonstruovat do tvaru očekávaného knihovnou pro ověření. To je výhodné proto, že experimentátor může velmi rychle upravovat význam opkódu nebo přeskládat pořadí zásobníku. Současně je to ale nevýhodné, protože výsledná konstrukce je křehká a jen slabě formalizovaná.

Model A je také dobrým příkladem toho, jak se v Bitcoinu střetává čistá kryptografická intuice s omezeními skriptového jazyka. V klasické kryptografické knihovně je přirozené pracovat s veřejným klíčem o délce stovek až tisíců bajtů a s podpisem o obdobném řádu velikosti. Bitcoin Script je však historicky optimalizován pro malé položky zásobníku a jednoduché manipulační operace. Jakmile musí návrh dělit podpis i klíč na bloky po 520 bajtech a tyto bloky znovu skládat ve validační logice, je zřejmé, že nejde o přirozené prostředí pro velkoobjemová podpisová data.

### 5.1.1 Silné stránky modelu A

Největší silou tohoto přístupu je jeho didaktičnost a experimentální hodnota. Umožňuje velmi rychle ověřit základní otázky: lze danou knihovnu připojit do Bitcoin Core, lze zkonstruovat witness nebo script data tak, aby se dostala do interpretru, a lze na nich nad Bitcoin transakcí provést verifikaci bez zásadního přepisování celé peněženky. Pro první výzkumnou fázi je právě taková jednoduchost zásadní.

Další výhodou je přímé odhalení praktických limitů. Pokud je podpis příliš dlouhý, projeví se to okamžitě ve složitosti witness skriptu a v počtu potřebných push operací. Pokud je zvolený formát zprávy nešikovný, projeví se to okamžitě v signeru. Model A tedy funguje jako rychlý stres test hypotézy, že určitý post-kvantový algoritmus může být vůbec zasazen do bitcoinového prostředí.

### 5.1.2 Slabé stránky modelu A

Naopak hlavní slabinou modelu A je nízká kompatibilita s architekturou Bitcoinu po SegWitu a Taprootu. Moderní Bitcoin se u nových návrhů nesnaží zatěžovat Script obecnou složitostí, pokud lze nové chování vyjádřit přes witness verze, adresní formáty a specializovanější validační větve. Přidávání nových opkódů bývá kontroverzní a vyžaduje velmi silné odůvodnění. U post-kvantových podpisů, které navíc přinášejí velká data, je tato cesta ještě méně přitažlivá.

Slabinou je i nízká formalizace významu jednotlivých bajtů a parametrů. Pokud konstrukce používá lokální heuristiky pro počet chunků, ad hoc dummy sighash nebo externí pomocný signer, je velmi obtížné z ní odvodit návrh vhodný pro standardizační dokument nebo interoperabilní wallet implementaci. Z výzkumného hlediska je to akceptovatelné. Z návrhového hlediska je to však jen první krok.

### 5.2 Model B: hybridní SegWit/Taproot-like witness model

Druhý model využívá myšlenku, že nový výstup zůstane navenek podobný moderním bitcoinovým výstupům, ale witness data rozšíří o post-kvantovou složku. Konkrétně je výstup reprezentován 32bytovým witness programem `Q`, který vznikne jako tweak interního x-only klíče `P` pomocí komitmentu k post-kvantovému veřejnému klíči a identitě použité kryptografické sady. Při utrácení pak witness nese dvě nezávislé autorizační stopy: Schnorrův podpis proti `Q` a post-kvantový podpis proti stejnému sighashi.

Tento model je hybridní ve dvou smyslech. Kryptograficky kombinuje klasický a post-kvantový podpis. Protokolově kombinuje nový witness formát s již známými principy Taprootu, například x-only klíči, tweakem a BIP341 sighashem. Díky tomu výrazně lépe navazuje na stávající architekturu Bitcoinu. Peněženka může generovat Bech32m adresy, PSBT může nést signing data v proprietárních polích a validační cesta znovu využívá velkou část existující infrastruktury.

Z pohledu konsenzu je tento model navržen jako kandidát pro backward-compatible rozšíření. Nový witness význam lze chápat jako restriktivnější interpretaci nové witness verze. V experimentální implementaci je sice realizován v samostatném výzkumném forku, ale jeho struktura je záměrně zvolena tak, aby připomínala realistický soft-forkový směr: oddělená aktivace, policy gating, nový witness formát, Bech32m adresace a explicitní práce s witness verzí.

Na rozdíl od modelu A není jádrem návrhu samotný nový opkód, ale nový formát výstupu a witnessu. To odpovídá modernímu způsobu, jakým se v Bitcoinu rozšiřuje podpisová logika. Adresa reprezentuje pouze program a podstatná část autorizačních dat se odhaluje až při utrácení. Díky tomu lze zachovat kompaktní funding transakce a současně vynutit silnější validační pravidla při spendu.

Zásadní součástí modelu B je komitmentová obálka. Ta odděluje identitu kryptografické sady od konkrétní podoby veřejného klíče a zároveň vytváří prostor pro budoucí rozšiřování. Místo prostého „hash(public key) + identifier“ používá návrh strukturovaný payload s verzí, rezervovanými příznaky a možností rozšíření přes `extension_root`. Tím se zvyšuje šance, že by případný budoucí návrh nemusel kvůli každé drobné evoluci znovu redefinovat celý formát witnessu.

### 5.2.1 Vnitřní logika hybridní autorizace

Smyslem hybridní autorizace není pouze „mít dva podpisy místo jednoho“. Důležité je, jak jsou tyto dvě vrstvy svázány. V navrženém modelu tvoří secp256k1 vrstva kotevní mechanismus do stávajícího bitcoinového světa. Výstup je reprezentován tak, jak je pro moderní Bitcoin přirozené: x-only programem a Bech32m adresou. Post-kvantová vrstva je pak komitována do tohoto výstupu a zároveň při utrácení zveřejněna a ověřena.

Takové uspořádání přináší několik efektů. Umožňuje standardním bitcoinovým nástrojům nadále rozpoznat základní tvar výstupu. Peněžence dovoluje znovu použít značnou část logiky pro tvorbu sighashe a práci s witness. A především dovoluje jasně oddělit dvě bezpečnostní role: klasická vrstva zajišťuje kompatibilní navázání na existující ekosystém, post-kvantová vrstva zajišťuje další nezávislý podpisový faktor.

### 5.2.2 Proč je witness verze vhodnějším rozhraním než nový opkód

Witness verze jsou v současném Bitcoinu přirozeným místem pro zavádění nových podpisových významů. Starší uzly je umějí přeposílat a ukládat, i když nerozumějí jejich plné sémantice, a novější uzly nad nimi mohou zavést přesnější omezení. To není triviální detail. Znamená to, že nový podpisový model může být navenek zabalen do formy, která už je v protokolu očekávaná a která má předem danou adresní reprezentaci.

Nový opkód naproti tomu obvykle znamená zásah do obecné skriptové sémantiky. U soft-forkového návrhu by se muselo velmi pečlivě zdůvodnit, proč je takový zásah potřebný a jak přesně se chová vůči starším uzlům. U witness verze je tato argumentace přirozenější, protože už historicky sloužila jako mechanismus pro evoluci podpisového modelu.

### 5.2.3 Závislost na secp256k1 jako vědomý kompromis

Častou námitkou proti hybridnímu modelu je, že ponechává secp256k1 v autorizačním řetězci, a tedy není „čistě post-kvantový“. Tato námitka je správná, ale ne nutně diskvalifikující. V kontextu Bitcoinu je třeba hodnotit nejen kryptografickou čistotu, ale i cestu přijetí. Pokud secp256k1 podpis slouží primárně jako kompatibilní kotevní vrstva, může být přítomnost klasické kryptografie ospravedlnitelná jako přechodové řešení, zejména v době, kdy kvantová hrozba ještě není bezprostřední.

Tento kompromis má ale hranice. Hybridní model by ztratil smysl, pokud by klasická vrstva zůstala jedinou skutečně důležitou částí autorizace a post-kvantová vrstva byla jen dekorací. Proto experimentální návrh ověřuje obě vrstvy explicitně a obě musí uspět, má-li být spend uznán za validní.

### 5.3 Srovnání modelů

Model A minimalizuje návrhovou složitost, ale maximalizuje migrační náklady. Model B naopak maximalizuje integraci do stávající architektury, ale za cenu vyšší vnitřní složitosti a dočasné závislosti na klasické kryptografii. Z hlediska experimentální práce je však toto rozdělení výhodné. První model odpovídá otázce, zda lze PQ podpisy do Bitcoinu vůbec mechanicky začlenit. Druhý model odpovídá otázce, jak by taková integrace mohla vypadat v architektuře, která respektuje evoluční povahu Bitcoinu.

| Vlastnost | Model A: přímý PQC opkód / skript | Model B: hybridní witness model |
| --- | --- | --- |
| Konsenzuální charakter | hard-forkově orientovaný | soft-forkově orientovaný |
| Vazba na stávající adresy | slabá | vysoká |
| Potřeba klasického podpisu | ne | ano, jako hybridní kotevní vrstva |
| Dopad na peněženky | vysoký, nutnost nového workflow | střední, lze navázat na SegWit/Taproot idiomy |
| Implementační jednoduchost | vyšší v prototypu | nižší v prototypu |
| Migrační proveditelnost | nízká | podstatně vyšší |
| Vhodnost pro výzkumný PoC | velmi vysoká | vysoká |
| Vhodnost pro realistický upgrade | nízká | střední až vysoká |

Z tabulky je patrné, že oba modely mají v projektu odlišnou roli. Model A funguje jako implementační sonda. Odpovídá na otázku, zda je technicky možné přivést post-kvantový podpis až do skriptové validace. Model B funguje jako architektonická hypotéza. Odpovídá na otázku, jak by mohl vypadat návrh, který je více v souladu s historickým vývojem Bitcoinu a jeho přístupem k evoluci konsenzu.

Z tohoto pohledu nejde o konkurenci dvou stejně zralých návrhů. Jde o výzkumnou posloupnost. První model ukazuje minimum potřebné pro experiment. Druhý model ukazuje, co je potřeba doplnit, aby se z experimentu stala serióznější architektonická varianta.

### 5.4 Migrační scénáře

Při praktickém uvažování o zavedení post-kvantových autorizací lze rozlišit několik migračních scénářů. První scénář je čistě dobrovolný a dlouhodobý. Uživatelé by postupně převáděli prostředky na nové hybridní adresy, aniž by byl starší model zakázán. Druhý scénář je preferenční. Nové peněženky a burzy by postupně začaly hybridní adresy upřednostňovat, zatímco starší formáty by zůstaly funkční. Třetí scénář je bezpečnostně motivovaný. V okamžiku výrazně rostoucí kvantové hrozby by se mohly zavést silnější pobídky nebo restrikce pro používání starších výstupů.

Model A je pro tyto scénáře nevhodný, protože nedává hladkou cestu peněženkám a adresám. Model B je naopak navržen právě s ohledem na to, že migrace v Bitcoinu musí probíhat postupně a že po dlouhou dobu budou vedle sebe existovat různé úrovně kryptografické připravenosti. Tato koexistence je spíše vlastností než chybou. Odpovídá tomu, jak se Bitcoin historicky měnil.

## 6 Experimentální implementace

### 6.1 První prototyp ve složce `first_attempt`

Raný prototyp je uložen v adresáři `first_attempt` a tvoří ho zejména dvě části: jednoduchý externí signer v `first_attempt/signer-poc/signer.cpp` a modifikace interpretru ve větvi `first_attempt/bitcoin2`. Tento prototyp používá knihovnu liboqs a je pevně navázán na schéma ML-DSA-44, respektive kompatibilní označení Dilithium2. Z pohledu výzkumu je podstatné, že zde ještě neexistuje obecný registry model kryptografických sad ani oddělení konsenzuální a peněženkové vrstvy.

V interpretru je zavedena vlastní validační větev, která rekonstruuje podpis a veřejný klíč z více položek zásobníku a následně volá `OQS_SIG_verify`. Podpis i veřejný klíč jsou kvůli limitu 520 bajtů pro push operace děleny na chunky. Nad nimi pracuje pomocný skript využívající vlastní opkód `OP_DILITHIUM_VERIFY`, jehož číselná hodnota je `0xbb`, spolu s `OP_PICK`, `OP_VERIFY` a pomocnými manipulacemi se stackem. Externí `signer-poc` používá pro stejný bajt pouze lokální název `OP_swapped_block`. Tato konstrukce je vhodná pro prototypování, ale jen obtížně by se převáděla do standardního peněženkového workflow.

Dalším výrazným omezením je zjednodušené podepisování. Signer používá fixní dummy sighash `0xaa...aa` místo plné implementace BIP143 nebo BIP341. To je zcela přijatelné pro experiment zaměřený na ověření integrace knihovny a serializace witness dat, ale nikoli pro návrh, který by měl sloužit jako argument pro realistický protokolový upgrade. Význam tohoto prototypu proto nespočívá v úplnosti, ale v tom, že odkryl praktické problémy s velikostí podpisů, s chunkingem witness dat a s tím, jak nepohodlné je vnášet velké PQ objekty přímo do skriptového jazyka.

Z implementačního hlediska je pro první prototyp charakteristické silné provázání mezi signerem a validační logikou. Signer implicitně ví, kolik chunků bude podpis a veřejný klíč přibližně potřebovat, a witness skript tuto znalost používá. To sice umožňuje rychlý experiment, ale znamená to, že konstrukce není samopopisná ani robustní vůči změně algoritmu nebo parametrizace. Jakmile by se změnily délky klíčů či podpisů, bylo by nutné upravit signer, skript i validační očekávání.

První prototyp také názorně ukazuje, proč je obtížné oddělit konsenzuální a peněženkovou vrstvu, pokud je návrh postavený přímo na vlastním skriptu. Peněženka nebo uživatel musí rozumět tomu, jaký witness skript je třeba vytvořit, kolik položek bude na stacku, v jakém pořadí mají být naskládány a jak se serializují do raw transakce. To je přesně ten typ složitosti, který je v moderním Bitcoinu obvykle abstrahován do vyšší vrstvy a před uživatelem skryt.

### 6.1.1 Co první prototyp splnil

Přesto by bylo chybou první prototyp podceňovat. Splnil důležitou výzkumnou roli. Dokázal, že je možné:

1. propojit Bitcoin Core s knihovnou liboqs,
2. přidat nový opkód do skriptového jazyka,
3. rekonstruovat velké podpisové a klíčové objekty ze stacku,
4. úspěšně ověřit Dilithium podpis nad daty souvisejícími s bitcoinovou transakcí.

To jsou důležité milníky, protože bez nich by další architektonická diskuse mohla zůstat příliš spekulativní. První prototyp tak plní roli technického „proof of possibility“.

### 6.1.2 Co první prototyp neřeší

Naopak neřešené zůstávají zejména tyto oblasti: standardní sighash, adresní reprezentace vhodná pro běžné použití, kompatibilní wallet workflow, oddělení protokolového formátu od lokálních vlastností knihovny a robustnější testování. Právě tyto body se staly hlavní motivací pro vznik druhého, podstatně strukturovanějšího prototypu.

### 6.2 Druhý prototyp v hlavní větvi repozitáře

Druhý prototyp představuje výrazně zralejší experimentální návrh. Jeho specifikace je popsána v `doc/pqc-spec.md` a architektura v `doc/pqc-experiment.md`. V tomto návrhu je zavedena experimentální witness verze 2 s 32bytovým programem. Výstupní program reprezentuje x-only klíč `Q`, který vzniká jako Taproot-like tweak interního klíče `P` pomocí komitmentu `TaggedHash("PQCCommit", payload)`. Payload je explicitně verzovaný a zahrnuje `suite_id`, rezervované příznaky, informaci o přítomnosti rozšiřujícího kořene a hash kanonického post-kvantového veřejného klíče.

Významným posunem oproti prvnímu prototypu je zavedení stabilního registru kryptografických sad v `src/crypto/pqc.*`. Místo lokálního rozhodování podle toho, co právě nabízí běhová instance liboqs, je protokolová identita svázána s explicitním `pqc_suite_id`. To odstraňuje problém build-dependent významu jednoho bajtu v witnessu. Experimentální větev tímto krokem přestává být pouze demonstrací volání knihovny a začíná se chovat jako systematičtější návrh protokolové vrstvy.

Tento posun je z hlediska návrhu zásadní. Pokud má být určitý bajt v witnessu součástí protokolu, nesmí jeho význam záviset na tom, jakou verzi knihovny má zrovna nainstalovaný konkrétní uzel. Protokolová identita musí být určena repozitářem a specifikací, nikoli runtime introspekcí cizí knihovny. Druhý prototyp proto používá liboqs pouze jako implementační backend, nikoli jako autoritu pro význam protokolových identifikátorů.

### 6.2.1 Kanonický registry model

Registry v `src/crypto/pqc.*` plní několik úloh současně. Jednak mapuje stabilní `suite_id` na jméno sady a očekávané délky klíčů a podpisů. Dále určuje, zda má sada fixní nebo variabilní délku podpisu. A konečně ověřuje, zda běhová metadata poskytnutá liboqs skutečně odpovídají tomu, co repozitář deklaruje jako kanonickou definici. Pokud se neshodují, sada je považována za nedostupnou.

Toto řešení není jen implementační detail. V podstatě zavádí malou, ale důležitou vrstvu protokolové hygieny. Zabraňuje tomu, aby totéž `suite_id` znamenalo na různých buildec odlišné algoritmy nebo odlišné délkové limity. V akademickém kontextu je to cenný posun od „zkouším nějakou PQC knihovnu“ k „navrhuji specifikovaný protokolový formát“.

### 6.2.2 Komitmentová obálka

Dalším významným konstrukčním krokem je zavedení verzované komitmentové obálky. Namísto prostého komitmentu k hashovanému veřejnému klíči je zavedena struktura s explicitním `commitment_version`, `suite_id`, `flags`, indikací přítomnosti `extension_root` a se samotným `key_commitment`. Toto řešení přináší dvě hlavní výhody. Za prvé odděluje identitu algoritmu od budoucí evoluce formátu. Za druhé vytváří prostor pro další rozšíření bez nutnosti redefinovat základní adresní schéma.

V kryptografickém návrhu je podobná explicitnost velmi cenná. Snižuje riziko, že budoucí rozšíření bude nutné řešit ad hoc přilepováním dalších bajtů bez jasné sémantiky. Zároveň lépe vyhovuje akademickému požadavku na systematický popis formátu.

### 6.3 Peněženka, RPC a PSBT

Prototyp dále přidává RPC rozhraní `getnewpqcaddress`, `spendpqc` a `createpqcpsbt` v `src/wallet/rpc/pqc.cpp`. Tato rozhraní umožňují generovat experimentální PQC adresy, ukládat signing metadata do peněženky, vytvářet PSBT s proprietárními PQC poli a následně sestavit a podepsat transakci. To je podstatný rozdíl oproti prvnímu prototypu, kde uživatel v zásadě pracuje s ručně zkonstruovaným witness skriptem a raw transakcí.

V peněžence jsou experimentální metadata ukládána per witness program. Tato data zahrnují interní secp256k1 klíč, identifikátor PQC sady, post-kvantový veřejný klíč a post-kvantový tajný klíč. Z hlediska bezpečnosti jde pouze o výzkumné řešení, protože produkční peněženka by neměla takto přímo persistovat citlivý materiál bez dalšího zabezpečení a bez promyšleného modelu obnovy. Pro potřeby této práce je však takové zjednodušení přijatelné, protože cílem je prokázat průchod dat všemi relevantními vrstvami systému.

PSBT integrace má v práci zvláštní význam. Umožňuje totiž oddělit dvě role: sestavení transakce a její podepsání. To je v bitcoinovém ekosystému standardní vzor používaný jak u hardware wallet, tak u vícekomponentových signing workflow. Tím, že experimentální větev přidává signing data do proprietárních PSBT polí, ukazuje, že post-kvantová autorizace nemusí být pevně svázána pouze s jedním typem wallet internals. Naopak lze ji přenášet přes stejný typ mezivrstvy, jaký se používá i u jiných moderních bitcoinových toků.

Právě tento aspekt zvyšuje přesvědčivost prototypu. Návrh, který funguje jen jako jeden monolitický RPC call v upraveném uzlu, je cenný, ale omezený. Návrh, který lze vyjádřit i přes PSBT, je už podstatně bližší tomu, co by jednou mohlo být součástí širšího ekosystému.

### 6.4 Validace a testy

Současná větev obsahuje kromě vlastní implementace také sadu automatizovaných testů. Jednotkové testy v `src/test/pqc_tests.cpp` pokrývají dummy sadu, stabilitu registru algoritmů, serializaci komitmentové obálky i validní witness případ. Funkční test `test/functional/wallet_pqc.py` pak ověřuje end-to-end scénář: aktivaci experimentálních pravidel, generování adresy, funding, PSBT workflow, vlastní utracení a inspekci witness stacku. K dispozici jsou také testy policy a peněženky.

Tato testovací vrstva je důležitá z metodického hlediska. Bez ní by experimentální větev byla pouze demonstrací jedné úspěšné transakce. Díky testům lze tvrdit, že návrh není jen ručně odladěný happy path, ale že má alespoň základní vlastnosti reprodukovatelného výzkumného artefaktu.

Je třeba dodat, že ani tak testovací pokrytí není úplné. Chybí zejména důkladnější fuzzing parseru witness dat, delší běhy benchmarků s opakováním a širší sada negativních testů zaměřených na nekorektní délky, poškozené signing metadata nebo hraniční hodnoty policy limitů. Pro diplomovou práci je však důležité, že tato omezení jsou explicitně přiznána a že prototyp má alespoň konzistentní testovací minimum.

### 6.5 Implementační rozdíl mezi oběma prototypy

Pokud oba prototypy porovnáme čistě z pohledu kódu, je mezi nimi vidět posun od „lokální integrace knihovny“ k „vrstvenému návrhu systému“. První prototyp zasahuje zejména do skriptového interpretru a externího signeru. Druhý prototyp zasahuje do více vrstev: crypto registry, interpreter, policy, PSBT, wallet persistence, RPC i funkčních testů. Tato šíře změn sama o sobě ukazuje, že seriózní post-kvantový návrh pro Bitcoin nelze řešit izolovanou úpravou jedné funkce.

Právě tento poznatek považuji za jeden z důležitých výstupů práce. Post-kvantová migrace není „další podpisový algoritmus“. Je to zásah do více vrstev, který musí být od počátku navržen jako celistvý systém.

### 6.6 Metodika experimentálního vývoje

Z pohledu vývojového procesu byla práce vedena iterativně. Nejprve vznikl minimální prototyp, který ověřil samotnou možnost zavolat post-kvantové ověření z upraveného Bitcoin Core. Tento krok byl záměrně hrubý, protože jeho účelem nebylo vytvořit elegantní architekturu, ale co nejrychleji odpovědět na otázku, zda je vůbec technicky možné dostat velký post-kvantový podpis až do validačního toku.

Teprve poté následovalo přeformulování návrhu do podoby, která lépe odpovídá architektuře Bitcoinu. To vedlo k vytvoření druhé experimentální větve, v níž byla nejprve stabilizována identita kryptografických sad, následně komitmentový formát a teprve poté wallet a PSBT integrace. Jinými slovy, práce nepostupovala lineárně od teorie k perfektní implementaci. Postupovala od praktického experimentu k systematičtějšímu návrhu.

Tento postup považuji za vhodný i metodologicky. U tématu, kde není předem jasné, které problémy budou dominantní, má smysl nejprve vytvořit hrubý experiment a teprve na jeho základě formulovat disciplinovanější architekturu. V opačném případě hrozí, že bude velké úsilí investováno do formálně čistého návrhu, který však při prvním kontaktu s implementací narazí na zcela základní a předem nepředvídané limity.

Dalším prvkem metodiky bylo průběžné oddělování toho, co je „protokolová identita“, od toho, co je „vlastnost konkrétní knihovny“. Tento princip se naplno projevil ve druhé větvi u kanonického registru sad. Jde o metodickou lekci, která přesahuje samotné téma post-kvantové kryptografie. Jakmile má být určitý formát součástí protokolu, nesmí jeho význam záviset na lokálním stavu konkrétního build prostředí.

## 7 Návrh SegWit-based hybridního přístupu

### 7.1 Motivace

Pokud má být post-kvantová migrace v Bitcoinu realistická, musí navazovat na existující adresační, validační a peněženkové vrstvy. Právě proto je hybridní witness model založený na nové witness verzi vhodnějším směrem než přímé rozšíření skriptového jazyka. Umožňuje definovat nový typ výstupu s jednoznačným formátem witness stacku, s Bech32m adresací a s předvídatelnou interoperabilitou v peněženkách.

Zároveň jde o přístup, který respektuje historickou trajektorii Bitcoinu. SegWit i Taproot ukázaly, že inovace v autorizační vrstvě mají největší šanci na přijetí tehdy, když se formulují jako pečlivě ohraničené nové významy witness programů, nikoli jako radikální přepis celého skriptového modelu. Hybridní návrh tuto zkušenost přímo využívá.

### 7.2 Koncepce nové witness verze

Navržená witness konstrukce používá šest položek witness stacku: Schnorrův podpis, interní x-only klíč, paritu tweaku, identifikátor post-kvantové sady, post-kvantový veřejný klíč a post-kvantový podpis. Schnorrův podpis je ověřován proti výstupnímu klíči `Q`, čímž se zajišťuje vazba na klasický bitcoinový model. Následně se z `pqc_suite_id` a `pqc_pubkey` znovu vypočítá komitment a ověří se, že `Q` skutečně odpovídá zveřejněnému internímu klíči `P`. Teprve potom je ověřen post-kvantový podpis nad stejným sighashem.

Tento postup má několik výhod. Umožňuje sdílet signovaný message digest mezi klasickou i post-kvantovou vrstvou, což zjednodušuje peněženkovou implementaci. Současně dovoluje zkrátit on-chain reprezentaci výstupu na 32 bajtů a nezveřejňovat post-kvantový veřejný klíč při funding transakci. Výstup je tak z hlediska vzhledu blízký Taprootu, i když witness při utrácení nese podstatně větší data.

Hybridní witness verze má i metodickou výhodu: dává jasný bod, kde lze oddělit konsenzuální a policy interpretaci. Zatímco konsenzus ověřuje strukturu witnessu, vztah mezi `P`, `Q` a komitmentem a obě podpisové vrstvy, policy může navíc zavést restrikce pro velikost witness položek nebo nepovolené varianty, například annex. To je cenné zejména v experimentálním režimu, kde je vhodné oddělit „to, co je z definice platné“ od „toho, co chceme dočasně relayovat jako standardní“.

### 7.2.1 Witness stack jako smlouva mezi vrstvami systému

Jednou z nejzajímavějších vlastností návrhu je to, že witness stack funguje jako přirozené rozhraní mezi několika vrstvami: peněženkou, PSBT, serializací transakce a interpretem. Jeho podoba proto musí být dostatečně explicitní, aby ji uměla peněženka zkonstruovat a interpretr spolehlivě ověřit. Přesně z tohoto důvodu druhý prototyp používá pevně daný počet položek a explicitně definované délkové požadavky.

V akademickém textu je vhodné zdůraznit, že taková explicitnost není formalismus navíc. Právě podobné detaily rozhodují o tom, zda lze návrh stabilně testovat, dokumentovat a porovnávat mezi implementacemi. Pokud by witness formát byl definován jen volně, ztratila by práce velkou část své systematičnosti.

### 7.3 Adresy, peněženka a transakční workflow

Hybridní model je navržen tak, aby peněženka mohla generovat adresu bez toho, aby uživatel musel ručně skládat witness skript. Funkce `getnewpqcaddress` vygeneruje interní secp256k1 klíč, post-kvantový klíčový pár, vypočítá komitment, odvodí witness program `Q` a vrátí Bech32m adresu. Utrácení může proběhnout buď komfortní cestou přes `spendpqc`, nebo transparentnějším PSBT workflow přes `createpqcpsbt` a `walletprocesspsbt`. Tím je doloženo, že nová kryptografie nemusí zůstat pouze izolovanou úpravou konsenzu, ale může být integrována napříč relevantními vrstvami systému.

Tato část návrhu je důležitá i z uživatelského hlediska. Pokud by nový podpisový model vyžadoval, aby uživatel ručně pracoval s raw witness skripty, serializací a netriviálními parametry, byl by prakticky omezen na úzkou skupinu experimentátorů. Přítomnost adresního a RPC workflow neznamená jen pohodlí. Znamená to, že návrh je schopen alespoň v základní podobě vstoupit do stejného typu uživatelského rozhraní, v jakém dnes fungují běžné bitcoinové operace.

### 7.3.1 Peněženková metadata a jejich význam

U hybridního modelu je klíčové, aby peněženka uchovala více informací než u běžné Taproot adresy. Nestačí znát interní secp256k1 klíč. Je třeba uchovat i identitu použité post-kvantové sady, veřejný a tajný klíč této sady a někdy i přenosný signing payload pro PSBT workflow. To vede k důležitému závěru: post-kvantová migrace není jen otázkou nového typu adresy, ale i otázkou nového modelu správy klíčového materiálu v peněžence.

Právě zde vznikají další budoucí výzkumné otázky. Jak má vypadat seed backup pro hybridní klíče? Má být secp256k1 a post-kvantový klíč odvozen z jednoho master secret, nebo z více nezávislých zdrojů? Jak zajistit kompatibilitu s hardware wallet? Tyto otázky nejsou v experimentálním prototypu plně vyřešeny, ale práce je musí pojmenovat, protože přímo ovlivňují migrační proveditelnost.

### 7.4 Omezení návrhu

Hybridní přístup není definitivním řešením kvantové hrozby. Zůstává závislý na secp256k1, byť jen jako jedné části autorizační podmínky. Dále zatím neřeší plnohodnotný mechanismus fallbacku nebo recovery. Komitmentová obálka sice rezervuje `extension_root`, ale současná experimentální větev ho nepoužívá. Otevřenou otázkou zůstává i ekonomické ocenění validačních nákladů. Samotné rozšíření witnessu nestačí; síť potřebuje mechanismus, který sladí náklady verifikace a blokového prostoru s politikou relay a těžby.

Je také třeba zdůraznit, že experimentální witness verze 2 v repozitáři nepředstavuje návrh BIP ani kandidáta na nasazení do mainnetu. Jde o výzkumný prostor, který záměrně přejímá některé principy realistického soft-forkového návrhu, ale neřeší kompletní síťovou a sociální cestu přijetí. To je v práci důležité explicitně přiznat, protože právě přehnané zobecňování experimentálního forku bývá častou slabinou podobných projektů.

### 7.5 Průchod návrhu napříč vrstvami systému

Jedním z hlavních důvodů, proč považuji druhý prototyp za mnohem hodnotnější než první, je to, že demonstruje průchod návrhu napříč celým systémem. Na úrovni kryptografické vrstvy je definována kanonická identita sady a její limity. Na úrovni adresace vzniká witness program `Q` a z něj odpovídající Bech32m adresa. Na úrovni peněženky se ukládají metadata potřebná pro budoucí spend. Na úrovni PSBT se přenáší signing data mezi komponentami. Na úrovni interpretru dochází k finálnímu ověření witnessu. A na úrovni testů i benchmarků se celý tok ověřuje a měří.

Taková průřezová implementace je důležitá proto, že odhaluje problémy, které by při izolovaném návrhu zůstaly skryté. Například otázka, zda je `suite_id` stabilní, není jen problém kryptografické vrstvy. Ovlivňuje i to, co peněženka uloží, co PSBT přenese a co interpretr nakonec vyhodnotí. Podobně otázka velikosti podpisu není jen věcí witnessu. Ovlivňuje mempool policy, poplatky i blokovou kapacitu.

V tomto smyslu práce neukazuje jen konkrétní návrh, ale i metodický postup, jak podobné návrhy zkoumat. Nestačí přidat nový podpis do jedné funkce. Je třeba projít celý systém a zjistit, kde všude se dané rozhodnutí projeví. Pro diplomovou práci orientovanou na architekturu je to zásadní poznatek.

### 7.6 Varianty dalšího rozšíření hybridního modelu

Současný návrh rezervuje v komitmentové obálce prostor pro `extension_root`, ale nevyužívá ho. To je zajímavé místo pro další výzkum. Lze si představit, že by zde byl v budoucnu zakotven fallback mechanismus, alternativní recovery větev nebo dokonce další komitment k doplňkové autorizační politice. Tím by bylo možné rozšířit bezpečnostní model bez nutnosti znovu měnit základní formát adresy.

Další možnou variantou je sofistikovanější hybridita. Současný model používá jeden secp256k1 podpis a jeden post-kvantový podpis nad stejnou zprávou. Lze si však představit i model, v němž je jedna vrstva použita pouze pro aktivaci nebo nouzový recovery spend, zatímco druhá vrstva je primární. Takové varianty už ale přesahují rámec této práce a vyžadovaly by samostatnou bezpečnostní analýzu.

## 8 Experimentální vyhodnocení

### 8.1 Metodika

Benchmarky byly provedeny nad výzkumnou větví pomocí pipeline v `contrib/pqc-bench`. Ta kombinuje mikrobenchmarky kryptografických operací a `VerifyScript` s měřením velikosti transakcí a dopadu na blokový prostor v regtest prostředí. Pro tuto práci jsou nejdůležitější agregované výsledky uložené v `bench-results/20260406T062124Z/summary.md` a doplňkové porovnání se SegWit v0 a Taproot baseline v `bench-results/two-baselines-smoke/summary.md`.

Měření probíhalo na platformě x86_64 s procesorem AMD Ryzen 5 5600, kompilátorem GCC 11.4.0 a povolenou knihovnou liboqs. Jde o výzkumné benchmarky v profilu `smoke`, nikoli o dlouhodobou statistickou studii. Přesto poskytují dostatečně přesný obraz o relativních rozdílech mezi algoritmy.

### 8.2 Latence validace

V porovnání s Taproot baseline dosahuje experimentální `VerifyScript` latence přibližně 2.75x pro Dilithium2, 2.91x pro Falcon-512, 1.96x pro MAYO-1 a 16.65x pro SPHINCS+-SHA2-128f-simple. Tato čísla jsou důležitá, protože ukazují, že samotné kryptografické ověření není u některých schémat katastrofické. Dilithium2 i MAYO-1 se pohybují v jednotkách násobků Taprootu, což je z hlediska CPU stále výrazná, ale nikoli automaticky diskvalifikující penalizace.

Naopak SPHINCS+ představuje extrém. Vysoká doba ověření i podpisu potvrzuje, že hash-based schéma v této podobě není pro bitcoinový validační model vhodné, pokud by nebylo doplněno jinou amortizační nebo agregující technikou.

Je však třeba si všimnout ještě jedné věci. Mikrobenchmarky `VerifyScript` v hybridním modelu neměří čistý čas samotného post-kvantového ověření, ale celé ověření witnessu včetně klasické vrstvy a pomocné logiky. To znamená, že jde o metriku blízkou skutečné nákladovosti validace vstupu, nikoli pouze o laboratorní měření kryptografické knihovny. Právě proto je pro Bitcoin tak relevantní.

### 8.3 Dopad na velikost transakcí

Rozhodující problém se projevil při měření velikosti witness dat a celkové hmotnosti transakcí. Oproti Taprootu s hmotností přibližně 444 weight units dosahuje experimentální hybridní transakce:

| Schéma | Witness bytes | Weight | Násobek Taprootu |
| --- | ---: | ---: | ---: |
| Taproot | 66 | 444 | 1.00x |
| Dilithium2 | 3841 | 4171 | 9.39x |
| Falcon-512 | 1660 | 1991 | 4.48x |
| MAYO-1 | 1598 | 1928 | 4.34x |
| SPHINCS+-SHA2-128f-simple | 17227 | 17557 | 39.54x |

Z tabulky je patrné, že Bitcoin v první řadě naráží na problém blokového prostoru, nikoli pouze na kryptografickou latenci. I když MAYO-1 nebo Falcon-512 vycházejí relativně dobře z hlediska CPU, stále zvyšují hmotnost jedné transakce více než čtyřnásobně. Dilithium2 se blíží desetinásobku Taprootu. SPHINCS+ je pak z tohoto pohledu prakticky nepoužitelný.

Tyto výsledky jsou mimořádně důležité i pro ekonomickou vrstvu Bitcoinu. Pokud by se poplatky i nadále určovaly primárně podle vsize nebo weight, hybridní PQC transakce by byly výrazně dražší. To nemusí být samo o sobě špatně, protože větší spotřeba blokového prostoru má být dražší. Problém je v tom, že část nákladu leží i v CPU validaci a současný fee model není navržen tak, aby tyto dvě dimenze oceňoval odděleně. Post-kvantové podpisy tak zviditelňují širší otázku, zda dnešní cena transakcí dostatečně odpovídá všem relevantním nákladům na validaci.

### 8.4 Dopad na kapacitu bloku

Přepočet na odhadovaný počet spendů v 4 MWU bloku ukazuje praktický význam předchozích čísel. Zatímco Taproot baseline umožňuje přibližně 9007 spendů na blok, hybridní transakce s Dilithiem dosahuje jen asi 958 spendů, Falcon přibližně 2008 a MAYO-1 přibližně 2074. SPHINCS+ klesá na přibližně 227 spendů na blok.

To znamená, že i kdyby byla validační latence ještě přijatelná, přímé ukládání post-kvantových podpisů do witnessu zásadně snižuje propustnost systému. V tomto bodě se potvrzuje základní hypotéza práce: největší překážkou není samotné ověření podpisu, ale on-chain velikost autorizačních dat.

### 8.5 Interpretace výsledků

Výsledky je třeba interpretovat opatrně. Nejde o finální srovnání všech post-kvantových schémat ani o benchmarky na produkčním hardwaru těžařů. Přesto však mají vysokou výpovědní hodnotu. Zřetelně odlišují schémata, která jsou pro Bitcoin zcela nevhodná, od schémat, jež mohou být v hybridním modelu dál zkoumána.

Za nejzajímavější kandidáty se v tomto experimentu jeví MAYO-1 a Falcon-512, protože nabízejí rozumnější poměr mezi latencí a velikostí witnessu. Dilithium2 má výhodu standardizačního zázemí a silné podpory v ekosystému, ale jeho velikost podpisu zůstává pro Bitcoin významným problémem. SPHINCS+ je vhodný spíše jako kontrolní extrém než jako realistický kandidát pro základní on-chain autorizaci.

### 8.6 Rozpad výsledků podle algoritmů

#### 8.6.1 Dilithium2

Dilithium2 je pro tuto práci zvlášť důležitý kandidát, protože má silnou standardizační pozici a zároveň byl použit už v prvním prototypu. Jeho hlavní předností je relativně rozumná doba ověření a dobrá dostupnost v liboqs i v širším post-kvantovém diskurzu. Hlavní nevýhodou je velikost veřejného klíče a zejména podpisu. V hybridním bitcoinovém modelu se tak Dilithium2 ukazuje jako technicky integrabilní, ale prostorově drahý.

To je zajímavý závěr i z architektonického hlediska. Pokud bychom hodnotili pouze kryptografickou reputaci a ekosystémovou podporu, Dilithium2 by patřilo mezi nejsilnější kandidáty. Po započtení blokového prostoru však jeho pozice slábne. Bitcoin tedy přirozeně upřednostňuje jiné vlastnosti než obecné standardizační procesy v post-kvantové kryptografii.

#### 8.6.2 Falcon-512

Falcon-512 v experimentu vychází zajímavě tím, že má mnohem menší podpis než Dilithium2, což se pozitivně projeví na transakční hmotnosti. Na druhou stranu vykazuje velmi vysokou dobu generování klíčů a některé praktické vlastnosti jeho implementace bývají v praxi citlivější. V rámci bitcoinového workloadu se však právě menší podpis ukazuje jako velmi silná výhoda. Z hlediska blokového prostoru je Falcon-512 podstatně schůdnější než Dilithium2.

Tento výsledek ukazuje, že pro Bitcoin může být důležitější velikost podpisu než čistě akademická elegance či standardizační setrvačnost. Algoritmus, který je v obecném IT prostředí méně preferovaný, může být v prostředí přísně omezeného on-chain prostoru prakticky vhodnější.

#### 8.6.3 MAYO-1

MAYO-1 je v benchmarku jedním z nejzajímavějších výsledků. Nabízí relativně nízkou validační latenci a zároveň prostorové náklady blízké Falconu. To z něj v tomto experimentu činí velmi silného kandidáta pro další zkoumání. Současně je však třeba opatrnosti. Silný výkon v konkrétní implementaci a konkrétním benchmarku ještě neznamená automaticky nejlepší volbu pro dlouhodobý bitcoinový standard.

Z metodického pohledu je ale právě MAYO-1 příkladem, proč má smysl provádět implementační a benchmarkové srovnání více algoritmů. Kdyby se práce soustředila pouze na Dilithium jako nejznámější jméno, unikl by jí důležitý poznatek, že jiné sady mohou v bitcoinovém prostředí nabízet příznivější kompromis.

#### 8.6.4 SPHINCS+-SHA2-128f-simple

SPHINCS+ v experimentu slouží téměř jako hranice únosnosti. Jeho podpis je natolik velký, že dramaticky snižuje blokovou kapacitu a činí transakce extrémně těžkými. To neznamená, že jde o špatné schéma obecně. Znamená to však, že bez další komprese, agregace nebo jiného konstrukčního triku je pro Bitcoin v podobě přímého on-chain witness podpisu nevhodné.

Tento závěr je cenný, protože zpochybňuje jednoduchou intuici, že „stačí použít libovolné post-kvantové schéma a zbytek je otázka implementace“. Není. Vlastnosti schématu se v prostředí Bitcoinu proměňují v ekonomické a síťové důsledky mnohem příměji než v běžných aplikačních protokolech.

### 8.7 Důsledky pro návrh poplatků a policy

Benchmarky ukazují, že zavedení post-kvantových podpisů by nemuselo být problémem jen pro konsenzus, ale i pro mempool a fee market. Pokud by byly velké witness položky standardně relayované bez dodatečných omezení, mohlo by dojít k nechtěnému tlaku na mempool, block template selection a ekonomickou motivaci těžařů. Zároveň není zřejmé, zda stávající fee trh dostatečně oceňuje vyšší CPU náročnost některých schémat.

Pro budoucí návrhy z toho plyne, že policy vrstva nesmí být až dodatečným doplňkem. Musí být součástí návrhu od počátku. Stejně jako Taproot pracuje s validačním budgetem v tapscriptu, i případný PQC návrh by zřejmě potřeboval explicitnější model, jak ocenit výpočetní náklady a jak je sladit s blokovým prostorem.

### 8.8 Syntéza experimentálních zjištění

Při syntéze všech výsledků se ukazují tři hlavní závěry. První závěr je pozitivní: post-kvantové podpisy lze v Bitcoin Core experimentálně integrovat a lze vytvořit prototyp, který pokryje nejen samotné ověření, ale i adresaci, wallet workflow a PSBT. Druhý závěr je smíšený: z hlediska validační latence nejsou všechny post-kvantové kandidáty beznadějné a některé se pohybují v jednotkách násobků Taprootu. Třetí závěr je negativní: právě velikost witness dat vytváří mnohem silnější bariéru než samotný výpočet.

Pro další návrhy je tato trojice zjištění klíčová. Znamená totiž, že prostor pro výzkum stále existuje, ale je třeba jej směřovat jinam, než kam míří intuitivní první pokusy. Hlavní problém není „jak zavolat liboqs z interpretru“. Hlavní problém je „jak navrhnout takový systém, aby objem autorizačních dat nezničil ekonomiku blokového prostoru“.

## 9 Diskuse

### 9.1 Co ukázal první prototyp

První prototyp potvrdil, že čistě technická integrace liboqs do Bitcoin Core je relativně přímočará. Zároveň však ukázal, že tento pohled je zavádějící. Jakmile je třeba řešit chunking, standardní serializaci, skutečný sighash, adresní reprezentaci a peněženkové workflow, ukáže se, že samotné volání `OQS_SIG_verify` je ve skutečnosti ta nejmenší část problému.

### 9.2 Co ukázal druhý prototyp

Druhý prototyp ukázal, že je možné navrhnout podstatně disciplinovanější experimentální architekturu: se stabilními `suite_id`, s explicitní komitmentovou obálkou, s wallet a PSBT integrací a s automatizovanými testy. Tato větev tedy není jen implementačně lepší. Především lépe odpovídá tomu, jak se v Bitcoinu skutečně uvažuje o evoluci protokolu: přes přesně definované formáty, aktivaci, policy a wallet compatibility.

### 9.3 Otevřené otázky

Ani zralejší prototyp však neřeší několik zásadních otázek. Chybí model ekonomického ocenění drahých PQ ověření, chybí promyšlený migrační rámec pro již existující UTXO a není vyřešen fallback mechanismus pro případ ztráty nebo kompromitace části klíčového materiálu. Z praktického hlediska je důležitá i závislost na externí knihovně liboqs a na tom, jak stabilně budou jednotlivé implementace v čase dostupné a udržované.

Další otevřenou otázkou je přesná role hybridity v dlouhodobém horizontu. Je hybridní model pouze přechodová fáze před eventualitou čistě post-kvantových výstupů, nebo jde o trvale přijatelný kompromis? Na tuto otázku práce nedává definitivní odpověď. Přesto naznačuje, že v bitcoinovém prostředí může mít dlouhodobě velkou hodnotu i takové řešení, které není kryptograficky maximálně čisté, ale je výrazně lépe migrovatelné a systémově kompatibilní.

### 9.4 Důsledky pro budoucí návrhy

Budoucí návrhy by se podle mého názoru měly soustředit méně na samotnou výměnu kryptografického schématu a více na kompresi a strukturování witness dat. Pokud zůstane podpis o velikosti jednotek až desítek kilobajtů zveřejňován přímo on-chain při každém spendu, bude Bitcoin narážet na limity blokové kapacity bez ohledu na to, jak elegantní je dané schéma z hlediska bezpečnosti. Reálnou cestou mohou být hybridní modely s odloženým zveřejněním části dat, s vícevrstvými komitmenty nebo s pečlivěji definovanými recovery a migration cestami.

### 9.5 Bezpečnostní diskuse k hybridnímu modelu

Hybridní model má z bezpečnostního hlediska dvě základní přednosti. První je redundance: útočník musí uspět proti oběma podpisovým vrstvám, pokud má být spend uznán za validní. Druhá je kompatibilní integrace do současného bitcoinového workflow, která snižuje riziko, že by nová kryptografie byla zavedena příliš hrubě a vznikaly tím další implementační slabiny.

Současně však hybridní model zavádí i nové plochy útoku. Zvyšuje objem klíčového materiálu, který musí peněženka bezpečně spravovat. Přidává další parsery, serializační cesty a validační podmínky. A pokud by nebyla dobře navržena vazba mezi klasickou a post-kvantovou vrstvou, mohl by vzniknout nesoulad v tom, co obě vrstvy autorizují. Právě proto práce klade důraz na sdílený sighash a explicitní komitmentovou vazbu.

### 9.6 Migrační proveditelnost v ekosystému

Bitcoin není jen referenční implementace uzlu. Je to ekosystém burz, hardware wallet, knihoven, analytických nástrojů, custody řešení a účetních systémů. Návrh, který ignoruje tuto vrstvu, může být technicky správný, ale prakticky mrtvý. Z tohoto hlediska je největší výhodou hybridního modelu to, že se snaží co nejvíce mluvit jazykem současného ekosystému: adresy, witness programy, PSBT, wallet metadata.

To samozřejmě nezaručuje snadnou adopci. I hybridní model by vyžadoval rozsáhlé změny v knihovnách, wallet UI i testovacích vektorech. Přesto nabízí evoluční cestu. A právě evoluční cesta je v Bitcoinu obvykle podmínkou toho, aby se o návrhu vůbec dalo vážně uvažovat.

### 9.7 Hrozby validity experimentu

Při interpretaci výsledků je nutné být opatrný. Benchmarky byly provedeny na konkrétním hardwaru, v konkrétní verzi knihovny liboqs a v experimentálním forku. Výsledky se mohou lišit na jiných procesorech, s jinými kompilátory nebo při změně implementace backendu. Stejně tak použitý `smoke` profil není náhradou dlouhodobé statistické kampaně.

Další hrozbou validity je to, že porovnávané algoritmy nejsou v bitcoinovém prostředí stejně zralé. Některé mohou mít lépe optimalizované knihovny nebo stabilnější implementační podporu. Přesto však experiment zůstává hodnotný, protože srovnává algoritmy ve stejné infrastruktuře a stejným měřicím postupem. Výsledky proto nejsou absolutním verdiktem, ale důležitým komparativním signálem.

### 9.8 Vztah mezi výzkumným artefaktem a produkčním návrhem

Je důležité rozlišovat mezi výzkumným artefaktem a produkčním návrhem. Cílem této práce bylo prokázat proveditelnost, identifikovat hlavní architektonické kompromisy a kvantifikovat některé náklady. Cílem nebylo vytvořit patch připravený k upstream review v Bitcoin Core. Proto je zcela legitimní, že některé části prototypu jsou záměrně jednodušší, že peněženka ukládá citlivá data přímo a že aktivace je omezena na regtest.

Toto rozlišení je důležité i obhajobně. Síla práce nespočívá v tom, že by nabízela hotový konsenzuální návrh pro Bitcoin, ale v tom, že na konkrétním kódu a měřeních ukazuje, kde jsou skutečné problémy a které směry mají větší šanci na budoucí rozpracování.

### 9.9 Dopad na decentralizaci a provoz uzlů

Jedním z nejdůležitějších, ale někdy opomíjených kritérií v Bitcoinu je dopad na decentralizaci. Není dostatečné, aby nový návrh byl bezpečný v kryptografickém smyslu. Musí být také provozně únosný pro síť uzlů, která je decentralizovaná právě tím, že plnou validaci zvládne široké spektrum provozovatelů. Pokud by post-kvantové podpisy vedly k dlouhodobému růstu požadavků na disk, šířku pásma nebo CPU natolik, že by plné uzly byly výrazně méně dostupné, znamenalo by to architektonický problém i bez formálního porušení konsenzu.

Výsledky benchmarků naznačují, že tento problém je reálný především kvůli blokovému prostoru. Vyšší hmotnost transakcí znamená méně spendů na blok, ale také větší witness data k přenosu a archivaci. Uzel, který chce plně validovat a dále relayovat takové transakce, musí nést vyšší náklady. Proto by se v seriózní diskusi o post-kvantové migraci nemělo mluvit jen o bezpečnosti proti kvantovému protivníkovi, ale i o bezpečnosti decentralizační.

Právě zde se znovu ukazuje hodnota hybridního a evolučního přístupu. Pokud má být nový podpisový model do Bitcoinu někdy uveden, pravděpodobně to nebude jednorázovou a plošnou náhradou všech stávajících mechanismů. Spíše půjde o dlouhodobé období koexistence, experimentování a postupného omezeného nasazování, při němž bude možné sledovat i reálný dopad na provoz uzlů a celkovou ekonomiku sítě.

### 9.10 Meze backward compatibility

Přestože práce dává přednost soft-forkově orientovanému a hybridnímu směru, je důležité přiznat, že backward compatibility má své meze. Pokud by se kvantová hrozba stala akutní a současně by se ukázalo, že hybridní model je jen dočasným kompromisem, mohl by Bitcoin v dlouhém horizontu stejně narazit na potřebu hlubší změny. To znamená, že preference soft forku není dogma. Je to pragmatická volba odpovídající dnešnímu stavu systému a dnešnímu stupni nejistoty.

Zároveň však platí, že i kdyby byl jednou nutný radikálnější krok, předchozí hybridní a experimentální návrhy by nebyly zbytečné. Naopak by poskytly důležité zkušenosti s tím, jak do Bitcoinu bezpečně dostat větší podpisová data, jak integrovat nové algoritmy do wallet workflow a jak měřit dopady na blokový prostor a validaci. I dočasné a kompromisní návrhy tak mohou být cennou součástí dlouhodobé migrační cesty.

### 9.11 Kvantová bezpečnost jako technický i sociální problém

Bitcoin je v tomto tématu typickým příkladem systému, kde se technický problém nedá oddělit od problému sociálního. Lze si představit kryptograficky velmi silný návrh, který však nebude mít šanci na přijetí, protože příliš zatíží síť nebo bude příliš náročný na koordinaci. Stejně tak lze navrhnout migračně velmi opatrné řešení, které ale bude z pohledu čisté kryptografie jen mezistupněm.

Proto je správné chápat post-kvantovou migraci Bitcoinu jako problém socio-technický. Úspěch nebude záviset jen na tom, zda existuje bezpečné schéma, ale i na tom, zda lze takové schéma začlenit do konzervativního a decentralizovaného ekosystému, který se změnám přizpůsobuje pomalu a s velkou mírou opatrnosti. Právě v tomto ohledu je hlavní hodnotou práce to, že propojuje implementační experiment s architektonickou a migrační analýzou.

## 10 Budoucí práce

Přirozeným pokračováním této práce je rozšíření benchmarků do delších a opakovaných běhů na více hardwarových profilech. To by umožnilo lépe oddělit vlastnosti jednotlivých algoritmů od vlastností konkrétního měřicího prostředí. Dalším krokem by bylo doplnění silnějšího fuzzingu witness parseru a širší sady negativních testů.

Významným směrem dalšího výzkumu je také wallet a key management. Experimentální ukládání PQC signing dat do peněženky je pro proof-of-concept přijatelné, ale neřeší seed backup, hardwarové signery ani provozní model více zařízení. Pro reálnější návrh by bylo nutné prozkoumat, jak odvozovat nebo bezpečně uchovávat hybridní klíčový materiál a jak jej přenášet mezi zařízeními.

Další samostatnou oblast představuje ekonomický model validace. Pokud mají být post-kvantové podpisy někdy brány vážně jako kandidát pro Bitcoin, je nutné lépe formalizovat vztah mezi náklady na CPU, velikostí witness dat a fee politikou. To může vést k návrhu nových policy heuristik nebo dokonce k hlubší diskusi o tom, zda dnešní fee model adekvátně zachycuje všechny relevantní síťové náklady.

Z kryptografického hlediska by bylo vhodné zkoumat i jiné konstrukce než prosté zveřejnění plného post-kvantového podpisu ve witnessi. Výzkumný potenciál mají kompaktnější komitmentové modely, vícefázové autorizační mechanismy nebo takové hybridní konstrukce, které lépe amortizují objem dat mezi více spendy či více uživateli.

## 11 Závěr

Tato práce analyzovala současný podpisový model Bitcoinu, porovnala mechanismy protokolových upgradů a navrhla dva integrační modely pro zavedení post-kvantové kryptografie. První model, reprezentovaný raným prototypem s vlastním opkódem a přímým voláním liboqs, ukazuje, že technická integrace post-kvantového ověřování je možná, avšak architektonicky hrubá a migračně nevhodná. Druhý model, založený na hybridním witness formátu inspirovaném SegWit a Taprootem, nabízí výrazně lepší kompatibilitu se stávající architekturou Bitcoinu a představuje věrohodnější směr dalšího výzkumu.

Experimentální výsledky současně ukázaly, že klíčovou překážkou není pouze výpočetní náročnost ověření, ale zejména velikost podpisů a veřejných klíčů. Ta vede k dramatickému růstu hmotnosti transakcí a ke snížení počtu spendů, které lze zahrnout do jednoho bloku. Pokud má být post-kvantová migrace v Bitcoinu realistická, musí proto být hybridní, inkrementální a ekonomicky citlivá vůči blokovému prostoru.

Za hlavní přínos práce považuji spojení architektonické analýzy s implementačním experimentem. Místo abstraktní úvahy o tom, zda jsou post-kvantové podpisy pro Bitcoin vhodné, práce ukazuje, kde přesně narážejí na limity současného systému: v aktivaci, v peněžence, v policy a především v ceně on-chain dat. Tím vytváří základ pro další výzkum, který se může soustředit na pokročilejší hybridní konstrukce, kompaktnější witness modely a dlouhodobě proveditelnou migrační strategii.

### 11.1 Naplnění zadání práce

Je vhodné explicitně ukázat, jak text i implementace odpovídají původnímu zadání. První bod zadání, tedy analýza současného podpisového modelu Bitcoinu, je pokryt v kapitolách o ECDSA, Schnorru, Taprootu, typu výstupů a validačním toku Bitcoin Core. Druhý bod, tedy studium upgrade mechanismů, je pokryt kapitolou o hard forku, soft forku a aktivačních mechanismech v praxi Bitcoinu.

Třetí bod, návrh alespoň dvou integračních modelů s odlišnými konsenzuálními důsledky, je naplněn srovnáním přímého skriptového modelu a hybridního witness modelu. Čtvrtý bod, tedy vytvoření zjednodušených prototypů, je naplněn oběma implementačními větvemi, přičemž první odpovídá minimálnímu PoC s Dilithiem a druhá systematičtější experimentální integraci s více sadami a širším rozsahem vrstvení.

Pátý bod, SegWit-based hybridní přístup, tvoří jeden z hlavních pilířů práce a je rozpracován jak návrhově, tak implementačně. Šestý bod, experimentální vyhodnocení validační výkonnosti a dopadu na blokový prostor, je pokryt benchmarkovací pipeline a jejími výsledky. Zadání je tedy naplněno nejen formálně, ale i ve smyslu systematického propojení analýzy, návrhu, implementace a evaluace.

### 11.2 Hlavní přínosy práce

Za první hlavní přínos považuji systematické oddělení dvou úrovní problému: kryptografické proveditelnosti a architektonické přijatelnosti. Práce ukazuje, že možnost připojit post-kvantovou knihovnu do uzlu ještě neznamená, že je tím vyřešen problém migrace Bitcoinu.

Za druhý přínos považuji samotné experimentální artefakty. První prototyp slouží jako důležitý doklad základní technické proveditelnosti. Druhý prototyp pak ukazuje, že lze post-kvantové autorizační schéma rozpracovat mnohem hlouběji napříč více vrstvami systému. V kontextu diplomové práce je cenné, že jde o veřejně dostupný kód, který lze dále reprodukovat a rozvíjet.

Třetím přínosem je benchmarková evaluace, která převádí abstraktní debatu o post-kvantové bezpečnosti do konkrétních čísel. Z výsledků je patrné, že hlavní překážka neleží tam, kde by ji laik intuitivně čekal. Pro Bitcoin není dominantním problémem samotné ověření podpisu, ale jeho on-chain reprezentace a s ní spojený tlak na blokový prostor.

### 11.3 Praktická použitelnost výsledků

Výsledky práce jsou použitelné ve dvou směrech. V akademickém směru poskytují strukturovaný základ pro další výzkum post-kvantových autorizačních modelů v Bitcoinu, a to jak na úrovni čistého návrhu, tak na úrovni experimentální implementace. V inženýrském směru pak poskytují konkrétní vývojové artefakty, testy a benchmarky, na nichž lze stavět při dalším rozpracování wallet podpory, PSBT rozšíření nebo analýzy policy dopadů.

Současně tento draft vytváří vhodný podklad pro finální sazbu diplomové práce. Text už nyní obsahuje hlavní argumentační osu, rozpad do kapitol, technické odkazy na implementaci i experimentální výsledky. Další práce tak může být soustředěna spíše na jazykové broušení, převod do finální typografické šablony a doplnění obrázků, tabulek a formální bibliografie než na znovuvymýšlení samotného obsahu.

Z tohoto hlediska lze draft chápat jako téměř kompletní obsahové jádro práce, které už není jen poznámkovým materiálem, ale základem pro finální obhájenou verzi. Rozsahově i tematicky. I argumentačně.

## Literatura a použité zdroje

1. WUILLE, Pieter; NICK, Jonas; RUFFING, Tim. BIP340: Schnorr Signatures for secp256k1. Dostupné z: https://bips.xyz/0340
2. WUILLE, Pieter; NICK, Jonas; TOWNS, Anthony. BIP341: Taproot: SegWit version 1 spending rules. Dostupné z: https://bips.xyz/341
3. LOMBROZO, Eric; LAU, Johnson; WUILLE, Pieter. BIP141: Segregated Witness (Consensus layer). Dostupné z: https://bips.xyz/141
4. WUILLE, Pieter. BIP350: Bech32m format for v1+ witness addresses. Dostupné z: https://bips.xyz/350
5. NIST. FIPS 204: Module-Lattice-Based Digital Signature Standard. Publikováno 13. srpna 2024. Dostupné z: https://csrc.nist.gov/pubs/fips/204/final
6. Open Quantum Safe. liboqs overview. Dostupné z: https://openquantumsafe.org/liboqs/
7. Experimentální specifikace repozitáře: [doc/pqc-spec.md](/mnt/d/Downloads/bitcoin-master-fixed2/doc/pqc-spec.md)
8. Popis experimentální větve: [doc/pqc-experiment.md](/mnt/d/Downloads/bitcoin-master-fixed2/doc/pqc-experiment.md)
9. Audit návrhu: [doc/pqc-design-audit.md](/mnt/d/Downloads/bitcoin-master-fixed2/doc/pqc-design-audit.md)
10. Funkční test hybridního modelu: [test/functional/wallet_pqc.py](/mnt/d/Downloads/bitcoin-master-fixed2/test/functional/wallet_pqc.py)
11. Jednotkové testy PQC vrstvy: [src/test/pqc_tests.cpp](/mnt/d/Downloads/bitcoin-master-fixed2/src/test/pqc_tests.cpp)
12. Benchmark report s baseline srovnáním: [bench-results/two-baselines-smoke/summary.md](/mnt/d/Downloads/bitcoin-master-fixed2/bench-results/two-baselines-smoke/summary.md)
13. Agregovaný benchmark report: [bench-results/20260406T062124Z/summary.md](/mnt/d/Downloads/bitcoin-master-fixed2/bench-results/20260406T062124Z/summary.md)
14. První prototyp signeru: [first_attempt/signer-poc/signer.cpp](/mnt/d/Downloads/bitcoin-master-fixed2/first_attempt/signer-poc/signer.cpp)
15. První prototyp ověření v interpretru: [first_attempt/bitcoin2/src/script/interpreter.cpp](/mnt/d/Downloads/bitcoin-master-fixed2/first_attempt/bitcoin2/src/script/interpreter.cpp)
