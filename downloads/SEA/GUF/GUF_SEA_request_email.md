# GUF request email — ready to send

**To:** wsf@dlr.de  ← **not** `guf@dlr.de`
**Subject:** GUF data request — Southeast Asia AOI, 0.4 arcsec, scientific use
**Attach:** `DLR-GUF_OrderForm_SEA_FILLED.pdf` (in this folder)

> **Revised 2026-08-03** after the auto-reply from `guf@dlr.de`. Three changes:
> the address is now **wsf@dlr.de** (the GUF mailbox only returns a notice pointing
> there); the AOI is given as **upper-left / bottom-right corners**, the format they
> asked for; and a paragraph was added explaining why WSF cannot substitute for GUF
> here, to head off a second round-trip.
>
> ⚠️ Check the name field before sending. I filled it as **Xiao Tan**, inferred from
> the address `xiao.tan@polimi.it` — correct it if that is not how you want to be
> named on the licence.

---

Dear GUF/WSF team,

Thank you for pointing me to the World Settlement Footprint. I am writing to
wsf@dlr.de as your reply suggested.

I would still like to request the GUF dataset for scientific use. The completed
licence agreement and order form is attached.

**Requested resolution:** 0.4 arcseconds (~12 m), for scientific use.

**Area of interest** (Southeast Asia), WGS84 decimal degrees:

- Upper-left corner: 91.5 E, 29.5 N
- Bottom-right corner: 141.5 E, 11.5 S

We are already using WSF in this project — the 2019 layer is downloaded and we plan
to add 2015 — so the request for GUF is not for lack of awareness of the newer
product. We specifically need GUF for its 2011 reference year: our analysis is
organised into epochs, and GUF is the only built-up dataset available to us for the
2010 epoch, which WSF does not cover. The two products are therefore complementary
here rather than alternatives, and GUF cannot be replaced by WSF for this purpose.

The data will be used in the ESA CCI High Resolution Land Cover project, as one of
the input land-cover datasets for a multi-source land-cover analysis over Southeast
Asia. Results will be published as academic research and made available free of
charge.

Our group has previously received GUF data from you under the same project for the
Amazon (Phase 1) and Phase 2 areas of interest.

I will of course cite the dataset as "Global Urban Footprint (GUF); DLR 2016",
together with Esch et al. (2018), Esch et al. (2017) and Esch et al. (2011) in any
scientific publication.

Thank you very much for your help.

Best regards,

Xiao Tan
Department of Civil and Environmental Engineering
Politecnico di Milano
xiao.tan@polimi.it

---

## Before you send

1. **Open the attached PDF and check it.** Section 2 ("Scientific") and section 1
   ("University/research institute") are ticked, along with the four use boxes and
   "Land use and land use change" — matching the Phase-2 form that DLR accepted.
2. **Sign it if your reader supports it.** The form has an "I have read the licence
   agreement" line; DLR expects a signed agreement, and a typed name in the Name
   field may not be enough. If in doubt, print/sign/scan, or apply a digital
   signature.
3. **Consider CC'ing whoever handled the earlier requests** (the Phase-2 form was
   submitted by Qiongjie Xu, qiongjie.xu@polimi.it) so DLR can link this to the
   existing project relationship.
4. **Send to `wsf@dlr.de`.** `guf@dlr.de` returns only an auto-reply advertising WSF
   and redirecting there; it does not appear to reach a person.

## If they decline

The auto-reply implies GUF is still available on request, but it is a deprecated
product and they may yet retire it. If DLR will not supply GUF, the 2010 built-up
slot has **no substitute** — WSF starts at 2015, and the other built-up products in
Table 1 (GHS BU LDS 1990/2000/2014, GHS BU S1 2016, GHS-BUILT-S 2018) all miss 2010
as well. In that case record 2010 as a genuine coverage gap rather than an
outstanding download, and update Table 2 accordingly.

## When the data arrives

- Put the tiles in `downloads/Southeast_Asia/2010/GUF_2011/`
- Add a row to `downloads/SEA/DOWNLOAD_MANIFEST.tsv`
- **NoData is 128** (255 = built-up, 0 = non-built-up) — mask it explicitly
- Update the GUF entry in `MOLCA_SEA_datasets.md` from blocked to complete
