package com.ultron.phone

import java.util.Calendar
import org.junit.Assert.assertEquals
import org.junit.Test

class CommandAlarmTest {
    private fun at(h: Int, m: Int, s: Int) = Calendar.getInstance().apply { set(2026, Calendar.DECEMBER, 22, h, m, s); set(Calendar.MILLISECOND, 0) }

    @Test fun anAlarmStandsInForATimerAndIsNeverEarly() {
        assertEquals(5 to 2, alarmFor(at(4, 37, 0), 25 * 60))
        assertEquals(5 to 3, alarmFor(at(4, 37, 1), 25 * 60)) // 5:02:01 would be missed by a 5:02 alarm
        assertEquals(0 to 10, alarmFor(at(23, 50, 0), 20 * 60)) // past midnight
    }

    @Test fun someTimersNoAlarmCanStandInFor() {
        assertEquals(null, alarmFor(at(4, 37, 0), 30)) // under a minute
        assertEquals(null, alarmFor(at(4, 37, 30), 86_400)) // would ring today, not tomorrow
    }
}
