package com.ultron.phone

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LessonsTest {
    private val tube = "com.example.tube"
    private fun spot(label: String, code: String = "", editable: Boolean = false, pkg: String = tube) = Spot(pkg, label, code, editable)
    private fun tap(label: String, code: String = "", on: Boolean? = null) = Act("click", tube, label, code, on = on)

    @Test fun lettersBecomeOneStep() {
        val steps = ArrayList<Act>()
        for (t in listOf("l", "lo", "lonely")) Lessons.add(steps, Act("type", tube, "Search", "box", t))
        Lessons.add(steps, tap("5"))
        Lessons.add(steps, tap("5")) // 55 on a calculator: both count
        assertEquals(listOf("lonely", "", ""), steps.map { it.text })
    }

    @Test fun findsTheSameControl() {
        val spots = listOf(spot("Home", "tab"), spot("Search", "tab"), spot("Search", "box", editable = true))
        assertEquals(1, Lessons.find(spots, tap("search", "tab")).first)
        assertEquals(2, Lessons.find(spots, Act("type", tube, "Search", "box", "x")).first)
        assertEquals(0, Lessons.find(spots, tap("Home", "renamed_tab")).first)
        assertEquals(0, Lessons.find(listOf(spot("Chats, 12 unread", "chats")), tap("Chats, 3 unread", "chats")).first)
        assertEquals(1, Lessons.find(listOf(spot("", "x"), spot("", "menu")), tap("", "menu")).first)
    }

    @Test fun aRowGoesByItsTitle() {
        val battery = Act("click", tube, "Battery, 100%", title = "Battery")
        assertEquals(0, Lessons.find(listOf(Spot(tube, "Battery, 42% - charging", "", false, "Battery"), spot("Storage")), battery).first)
        // One text of its own, "Kumar, Asha", has no title: Ravi is somebody else.
        assertEquals(null, Lessons.find(listOf(spot("Kumar, Ravi")), tap("Kumar, Asha")).first)
        assertEquals("Tap \"Battery\"", Lessons.say(battery))
    }

    @Test fun neverGuesses() {
        assertEquals("there are 2 called \"Like\"", Lessons.find(listOf(spot("Like", "like"), spot("Like", "like")), tap("Like", "like")).second)
        // The same row on the screen, but another person in it.
        assertEquals(null, Lessons.find(listOf(spot("Bob", "chat_row")), tap("Asha", "chat_row")).first)
        assertEquals(null, Lessons.find(listOf(spot("Asha", pkg = "com.example.other")), tap("Asha")).first)
        assertEquals(null, Lessons.find(listOf(spot("Order 7")), tap("Order 5")).first)
        assertEquals(null, Lessons.find(listOf(spot("Search")), Act("type", tube, "Search", text = "x")).first)
    }

    @Test fun aNumberThatNamesTheThingIsNotACounter() {
        fun finds(taught: String, now: String) = Lessons.find(listOf(spot(now, "same")), tap(taught, "same")).first == 0
        assertFalse(finds("Expand 3:33 AM alarm", "Expand 9:00 AM alarm"))
        assertFalse(finds("Light 1", "Light 2"))
        assertFalse(finds("10% tip", "20% tip"))
        assertFalse(finds("9:15 new alarm", "9:45 new alarm"))
        assertFalse(finds("3 new messages", "2 missed calls"))
        assertFalse(finds("Team 1, 3 unread", "Team 2, 3 unread"))
        assertTrue(finds("Team 1, 3 unread", "Team 1, 1,204 unread"))
        assertTrue(finds("Inbox 2 new", "Inbox 99+ new"))

        // The same in a row with a title: only its second line has the number.
        fun row(taught: String, now: String) = Lessons.find(listOf(Spot(tube, now, "row", false, now.substringBefore(","))), Act("click", tube, taught, "row", title = taught.substringBefore(","))).first == 0
        assertFalse(row("Alarm, 3:33 AM", "Alarm, 9:00 AM"))
        assertFalse(row("Light, 1", "Light, 2"))
        assertFalse(row("Alarm, 9:00 AM", "Alarm, 10:30 PM"))
        assertFalse(row("Alarm, 3:33 AM, Tomorrow", "Alarm, 9:00 AM, Mon, Tue"))
        assertTrue(row("Battery, 100%", "Battery, 42%"))
        assertTrue(row("Storage, 41.5 GB free", "Storage, 9 GB free"))
        assertTrue(row("Software update, Last checked Dec 25", "Software update, Last checked Dec 26"))
        assertTrue(row("Asha, See you at 5, 5:30 pm", "Asha, Thanks!, 6:10 pm"))
    }

    @Test fun aButtonGoesWithItsRow() {
        // Some clocks call it "Expand alarm" for every alarm, and the switch has no words at all.
        fun beside(near: String, label: String = "Expand alarm", code: String = "arrow") = Spot(tube, label, code, false, near = near)
        val expand = Act("click", tube, "Expand alarm", "arrow", near = "9:00 AM")
        assertEquals(null to "\"Expand alarm\" was next to \"9:00 AM\", but now it's next to \"3:33 AM\"", Lessons.find(listOf(beside("3:33 AM")), expand))
        assertEquals(1, Lessons.find(listOf(beside("3:33 AM"), beside("9:00 AM")), expand).first)
        assertEquals(null, Lessons.find(listOf(beside("3:33 AM", "", "onoff")), Act("click", tube, "", "onoff", on = true, near = "9:00 AM")).first)
        // Taught before rows were kept, or in a row without a number: as before.
        assertEquals(0, Lessons.find(listOf(beside("3:33 AM")), tap("Expand alarm", "arrow")).first)
        // Another kind of number, or none to be seen: also not the one you showed.
        assertEquals(null, Lessons.find(listOf(beside("10:30 PM")), expand).first)
        assertEquals(null, Lessons.find(listOf(beside("Kitchen 3")), expand).first)
        assertEquals(null to "\"Expand alarm\" was next to \"9:00 AM\", but I can't see that now", Lessons.find(listOf(beside("")), expand))
        assertEquals("\"Expand alarm\" was next to \"9:00 AM\", but now it's next to \"3:33 AM\"", Lessons.find(listOf(beside(""), beside("3:33 AM")), expand).second)
        assertEquals(null, Lessons.find(listOf(beside("9:00 AM\n11:00 AM")), Act("click", tube, "Expand alarm", "arrow", near = "9:00 AM\n10:00 AM")).first)

        assertEquals("9:00 AM", Lessons.near(listOf("Expand alarm", "9:00 AM", "9:00 AM", "Sun, Sat")))
        assertEquals("Light 2", Lessons.near(listOf("Light 2", "80%", "3 unread", "Last used 2 days ago")))
        assertEquals("", Lessons.near(listOf("4111 1111 1111 1111", "482913")))
        assertEquals("", Lessons.near(listOf("7", "8", "9", "Delete"))) // the keys of a calculator
        assertEquals("", Lessons.near(listOf("Your OTP", "482", "913")))
        assertEquals("", Lessons.near(listOf("CVV", "123")))
    }

    @Test fun leavesSecretsAlone() {
        assertTrue(Lessons.secret("Card", "", "4111 1111 1111 1111"))
        assertTrue(Lessons.secret("Enter OTP", "", "123456"))
        assertTrue(Lessons.secret("", "pin_entry", "1234"))
        assertTrue(Lessons.secret("Message", "", "my password is 48213"))
        assertFalse(Lessons.secret("Search", "search_box", "lonely by akon"))
        assertFalse(Lessons.findable(tap("")))
    }

    @Test fun saysTheSteps() {
        assertEquals("Open Tube", Lessons.say(Act("open", tube), "Tube"))
        assertEquals("Tap \"more options\"", Lessons.say(tap("", "more_options")))
        assertEquals("Switch \"Wi-Fi\" on", Lessons.say(tap("Wi-Fi", on = true)))
        assertEquals("Press Enter", Lessons.say(Act("press", tube, text = "enter")))
    }
}
