package com.ultron.phone

import com.ultron.phone.PilotRules.Step
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PilotRulesTest {
    @Test fun readsCommands() {
        assertEquals(Step("open", null, "Clock"), PilotRules.parse("open \"Clock\""))
        assertEquals(Step("click", 12), PilotRules.parse("`click #12`"))
        assertEquals(Step("type", 3, "say \"hi\" #9"), PilotRules.parse("type #3 \"say \\\"hi\\\" #9\""))
        assertEquals(Step("scroll", 4, "up"), PilotRules.parse("scroll up #4"))
        assertEquals(Step("scroll", null, "down"), PilotRules.parse("swipe up"))
        assertEquals(Step("scroll", 2, "up"), PilotRules.parse("swipe down #2"))
        assertEquals(Step("wait", null, "3000"), PilotRules.parse("wait 90000"))
        for (junk in listOf("I will click #3", "click", "press power", "type \"x\"", "")) assertNull(junk, PilotRules.parse(junk))
    }

    @Test fun asksBeforeRiskyTaps() {
        for (l in listOf("Send", "Buy now", "Delete chat", "Allow", "Pay ₹500", "भेजें")) assertTrue(l, PilotRules.risky(l, ""))
        for (l in listOf("Try 2 months for ₹0", "Start free trial", "Try it free", "Get Premium for $9.99")) assertTrue(l, PilotRules.risky(l, ""))
        for (l in listOf("Try again", "Get directions", "Start", "Subscriptions", "Headphones ₹1,299")) assertFalse(l, PilotRules.risky(l, ""))
        assertTrue(PilotRules.risky("", "")) // a button with no name at all
        assertTrue(PilotRules.risky("Enviar", "com.chat:id/send_button"))
        assertTrue(PilotRules.risky("", "com.chat:id/btnSend"))
        for (l in listOf("Search", "Alarm", "Settings", "Sender name", "Next")) assertFalse(l, PilotRules.risky(l, ""))
        for (l in listOf("Like asha's post", "Comment on Asha’s post", "Comment")) assertFalse(l, PilotRules.risky(l, ""))
        for (l in listOf("Post", "Post comment", "Delete Asha's post", "Share Asha's post")) assertTrue(l, PilotRules.risky(l, ""))
        assertTrue(PilotRules.risky("Comment", "", drafted = true)) // now it would publish
        assertTrue(PilotRules.enterIsSafe("Search settings", ""))
        assertFalse(PilotRules.enterIsSafe("Message", "com.chat:id/entry"))
    }

    @Test fun typedTextMayRunOverSeveralLines() {
        val got = PilotRules.commands("type #4 \"one\ntwo\"\npress enter").map { PilotRules.parse(it) }
        assertEquals(listOf(PilotRules.Step("type", 4, "one\ntwo"), PilotRules.Step("press", null, "enter")), got)
        assertEquals(listOf(null), PilotRules.commands("type #4 \"one\npress enter").map { PilotRules.parse(it) })
    }

    @Test fun tapsByNameNotByGuess() {
        val keys = listOf("clear", "delete", "3", "0", "", "Share", "Share")
        assertEquals(PilotRules.Step("click", null, "plus"), PilotRules.parse("click \"plus\""))
        assertEquals(2, PilotRules.pick(keys, null, "3").first)
        assertEquals(0, PilotRules.pick(keys, null, "Clear").first)
        assertEquals(null, PilotRules.pick(keys, 3, "").first) // "#3": the key 3, or the third one? Say its name
        assertEquals(4, PilotRules.pick(keys, 5, "").first) // no name: the number will do
        assertEquals(null, PilotRules.pick(keys, 2, "Like Sam's post").first) // not here: never tap something else
        assertEquals(null, PilotRules.pick(keys, null, "Share").first)
        assertEquals(6, PilotRules.pick(keys, 7, "Share").first)
    }

    @Test fun namedButtonsHaveNoNumberToGuess() {
        assertEquals("App: X\n#1 scroll area \"Feed\"\nbutton \"Like\"\n#3 button \"Share\"\n#4 button \"Share\"\n#5 button \"\"\n#6 field \"Comment\"\nswitch \"Wi-Fi\" on",
            PilotRules.listed("App: X\n#1 scroll area \"Feed\"\n#2 button \"Like\"\n#3 button \"Share\"\n#4 button \"Share\"\n#5 button \"\"\n#6 field \"Comment\"\n#7 switch \"Wi-Fi\" on"))
    }

    @Test fun carriesOnWhileTheButtonsStay() {
        assertTrue(PilotRules.sameControls(listOf("5", "plus", "4", "equals"), listOf("5", "plus", "4", "equals")))
        assertFalse(PilotRules.sameControls(listOf("Comment", "Share"), listOf("Add a comment", "Post", "Share")))
        assertFalse(PilotRules.sameControls(listOf("", ""), listOf("", ""))) // buttons without names prove nothing
    }

    @Test fun staysOutOfMoneyAndPasswordApps() {
        for (p in listOf("com.phonepe.app", "com.google.android.apps.nbu.paisa.user", "net.one97.paytm", "com.sbi.lotusintouch", "com.snapwork.hdfc",
            "com.google.android.apps.authenticator2", "com.x8bit.bitwarden", "com.google.android.permissioncontroller", "com.samsung.android.spay"))
            assertTrue(p, PilotRules.blocked(p))
        assertTrue(PilotRules.blocked("com.some.app", "My Bank"))
        for (p in listOf("com.android.settings", "com.google.android.deskclock", "com.whatsapp", "com.android.vending", "com.google.android.youtube"))
            assertFalse(p, PilotRules.blocked(p))
    }

    @Test fun hidesCodesAndCards() {
        assertEquals("Your code is [hidden]", PilotRules.redact("Your code is 482 913"))
        assertEquals("Visa [hidden]", PilotRules.redact("Visa 4111 1111 1111 1111"))
        assertEquals("Meeting at 10:30, room 204", PilotRules.redact("Meeting at 10:30, room 204"))
        assertFalse(PilotRules.typable("4111111111111111"))
        assertTrue(PilotRules.typable("I'll be there at 8"))
    }

    @Test fun asksEveryAiASecondTimeBeforeGivingUp() {
        val asked = mutableListOf<String>()
        fun run(answers: List<String?>): String? { asked.clear(); return PilotRules.quickest(mutableListOf("a", "b"), 5_000, { asked += "pause" }) { r -> asked += r; answers[asked.count { it != "pause" } - 1] } }
        assertEquals("ok", run(listOf("ok")))
        assertEquals(listOf("a"), asked)
        assertEquals("ok", run(listOf(null, null, "ok")))
        assertEquals(listOf("a", "b", "pause", "a"), asked)
        assertEquals(null, run(listOf(null, null, null, null)))
        assertEquals(5, asked.size)
        assertEquals(null, PilotRules.quickest(mutableListOf<String>(), 5_000, { error("no pause") }) { "x" })
    }

    @Test fun aStuckAiCostsTimeOnlyOnce() {
        val ways = mutableListOf("stuck", "quick")
        val step = { val t = System.nanoTime(); val said = PilotRules.quickest(ways, 300, { error("no pause") }) { r -> if (r == "stuck") Thread.sleep(3_000); r }; said to (System.nanoTime() - t) / 1_000_000 }
        val (first, waited) = step()
        assertEquals("quick", first)
        assertTrue("$waited ms", waited in 250..1_500)
        assertEquals(listOf("quick", "stuck"), ways)
        val (second, after) = step()
        assertEquals("quick", second)
        assertTrue("$after ms", after < 250)
    }

    @Test fun aPlainFirstAppNeedsNoAi() {
        val apps = listOf("Instagram", "YouTube", "YouTube Music", "Camera", "Settings")
        fun app(said: String) = PilotRules.firstApp(said, apps)
        for (said in listOf("Open Instagram and open reels", "open instagram", "Please open Instagram, then go to reels", "launch Instagram app and like a post", "Instagram kholo aur reels dikhao", "Instagram खोलो")) assertEquals(said, "Instagram", app(said))
        assertEquals("YouTube Music", app("open YouTube Music and play a song"))
        for (said in listOf("open camera settings", "open the door", "like the post in Instagram", "open Instagrammer", "scroll down", "")) assertNull(said, app(said))
    }

    @Test fun aSlowAiStillCounts() {
        assertEquals("slow", PilotRules.quickest(mutableListOf("slow", "broken"), 50, { error("no pause") }) { r -> if (r == "broken") error("away") else { Thread.sleep(300); r } })
    }

    @Test fun saysWhyNoAiAnswered() {
        assertTrue("limit" in PilotRules.silent(429))
        assertTrue("key" in PilotRules.silent(401))
        assertTrue("Try again" in PilotRules.silent(503))
    }

    @Test fun aResultMustBeOnTheScreen() {
        val wrong = "App: Calculator\ntext \"55\"\nbutton \"9\"\nbutton \"4\""
        assertEquals("9", PilotRules.unproved("5 + 4 = 9", wrong))
        assertEquals("9", PilotRules.unproved("5 plus 4 is 9.", wrong))
        assertEquals(null, PilotRules.unproved("5 + 4 = 9", wrong.replace("55", "9")))
        assertEquals(null, PilotRules.unproved("12 times 30 equals 1,360.", "text \"= 1360\""))
        assertEquals(null, PilotRules.unproved("Liked 2 posts.", "text \"Photogram\""))
        assertEquals(null, PilotRules.unproved("Settings is open.", wrong))
        // Xiaomi's calculator: the result can be tapped, so it is listed as a button. The key 9 still proves nothing.
        assertEquals(null, PilotRules.unproved("5 + 4 = 9", "button \"= 9\"\nbutton \"9\""))
        // "#9" is a place in our list: it proves nothing.
        assertEquals("9", PilotRules.unproved("5 + 4 = 9", "#9 button \"Clear\"\ntext \"55\""))
        assertEquals(null, PilotRules.unproved("5 + 4 = 9", "#3 button \"= 9\""))
        assertEquals("9", PilotRules.unproved("5 + 4 = 9", "#3 button \"9\"\nbutton \"= 55\""))
    }
}
