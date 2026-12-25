package com.ultron.phone

/** One voice of the phone's text-to-speech, without Android types, so a plain test can check the choice. */
data class VoiceInfo(val name: String, val lang: String, val country: String, val quality: Int, val network: Boolean, val installed: Boolean = true)

/** Which voice speaks. Android doesn't say whether a voice is male, so its name has to tell. */
object VoiceRules {
    // Google's voices are named like "en-in-x-end-local"; the three letters are the speaker.
    private val MALE = setOf("end", "ene", "gbb", "gbd", "rjs", "iol", "iom", "tpd", "hid", "hie", "ptd")
    private val FEMALE = setOf("ena", "enc", "gba", "gbc", "gbg", "fis", "sfg", "iob", "iog", "tpc", "tpf", "hia", "hic", "cfn", "afs", "pte")

    /** true = male, false = female, null = the name doesn't say. */
    fun isMale(name: String): Boolean? {
        val n = name.lowercase()
        val who = Regex("-x-([a-z]{3})").find(n)?.groupValues?.get(1)
        return when {
            who in MALE -> true
            who in FEMALE -> false
            Regex("female|smtf\\d").containsMatchIn(n) -> false // Samsung: en-IN-SMTf00, en-IN-SMTm00
            Regex("male|smtm\\d").containsMatchIn(n) -> true
            else -> null
        }
    }

    /**
     * The best voice of that language and sex: the same country first, then offline, then quality.
     * An offline voice still to be downloaded stays silent; its online twin speaks meanwhile.
     */
    fun pick(voices: List<VoiceInfo>, lang: String, country: String, male: Boolean): VoiceInfo? =
        voices.filter { it.lang == lang && isMale(it.name) == male && (it.installed || it.network) }
            .sortedBy { it.name }
            .maxWithOrNull(compareBy({ it.country == country }, { !it.network }, { it.quality }))
}
