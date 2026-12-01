import com.dynasty.army.ArmyRoster;
import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import java.util.Locale;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;
import org.joml.Vector3f;

/** Reads live model cuboids and real grip transforms without creating a Minecraft world. */
final class T35GuardTurnEnvelope {
    enum Role { BLADE, CROSSBOW, SHIELD }
    static final int[] DIRECTIONS = {0, 45, 90, 135, 170, -170};

    public static void main(String[] args) {
        System.out.println("track,direction,spacing,frame,slot,role,body_yaw,amount,sole_left,sole_right,left_x,left_z,right_x,right_z,grip_r_x,grip_r_y,grip_r_z,grip_l_x,grip_l_y,grip_l_z,body_min_x,body_min_y,body_min_z,body_max_x,body_max_y,body_max_z,view0_min,view0_max,view45_min,view45_max,view90_min,view90_max");
        for (String track : new String[]{"stationary", "carryover"}) {
            for (int yaw : DIRECTIONS) {
                for (float spacing : new float[]{2.5f, 2.2781756f, .35f}) {
                    for (int slot = 0; slot < 9; slot++) {
                        sample(track, yaw, spacing, slot);
                    }
                }
            }
        }
    }

    private static void sample(String track, int start, float spacing, int slot) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        Role role = Role.values()[slot % 3];
        Vec3 p = ArmyRoster.slot(Vec3.ZERO, start, slot, 0).scale(spacing / 2.5);
        for (int frame = 0; frame <= 12; frame++) {
            float progress = frame / 12f;
            float yaw = Mth.rotLerp(progress, start, Mth.wrapDegrees(start + (slot / 3 % 2 == 0 ? 90 : -90)));
            float amount = track.equals("carryover") ? .6f * (float) Math.pow(.6f, frame / 2f) : 0;
            float head = (float) Math.sin(progress * Math.PI) * (slot / 3 % 2 == 0 ? 30 : -30);
            model.pose(23 + progress * 2, amount, 44.5f + progress * 6,
                       head, 0, 0, 0, 0, 0, slot % 3, false);
            if (role == Role.CROSSBOW) model.poseHeldCrossbow();

            var pose = new PoseStack();
            pose.translate(p.x, p.y, p.z);
            pose.mulPose(Axis.YP.rotationDegrees(180 - yaw));
            pose.scale(-1, -1, 1);
            pose.translate(0, -1.501f, 0);
            var hull = new Bounds();
            var boots = new Bounds[]{new Bounds(), new Bounds()};
            walk(model.root, pose, hull, boots);
            assert Float.isFinite(boots[0].min[1]) && Float.isFinite(boots[1].min[1]);
            Vector3f[] grip = new Vector3f[2];
            for (int side = 0; side < 2; side++) {
                pose.pushPose();
                model.handTransform(pose, side == 1);
                grip[side] = pose.last().pose().transformPosition(new Vector3f());
                pose.popPose();
            }
            System.out.printf(Locale.ROOT, "%s,%d,%.8f,%d,%d,%s,%.5f,%.6f,%.8f,%.8f",
                track, start, spacing, frame, slot, role, yaw, amount, boots[0].min[1], boots[1].min[1]);
            for (var boot : boots) {
                write((boot.min[0] + boot.max[0]) / 2, (boot.min[2] + boot.max[2]) / 2);
            }
            for (var g : grip) write(g.x, g.y, g.z);
            write(hull.min);
            write(hull.max);
            for (int i = 0; i < 3; i++) write(hull.viewMin[i], hull.viewMax[i]);
            System.out.println();
        }
    }

    private static void write(float... values) {
        for (float f : values) System.out.printf(Locale.ROOT, ",%.8f", f);
    }

    private static void walk(DynastyCharacterModel.Joint joint, PoseStack pose, Bounds body, Bounds[] boot) {
        // Paid roles carry non-empty vanilla items. setupAnim hides the model-internal
        // sabre and keeps the held item in the separately rendered item layer.
        if (!joint.visible || joint.name.equals("weapon")) return;
        pose.pushPose();
        joint.transform(pose);
        for (var cube : joint.boxes) {
            for (int mask = 0; mask < 8; mask++) {
                var vector = new Vector3f((cube.x() + (mask & 1) * cube.w()) / 16,
                                         (cube.y() + ((mask >> 1) & 1) * cube.h()) / 16,
                                         (cube.z() + ((mask >> 2) & 1) * cube.d()) / 16);
                pose.last().pose().transformPosition(vector);
                body.add(vector);
                if (joint.name.equals("left_foot")) boot[0].add(vector);
                if (joint.name.equals("right_foot")) boot[1].add(vector);
            }
        }
        for (var child : joint.children) walk(child, pose, body, boot);
        pose.popPose();
    }

    private static final class Bounds {
        final float[] min = {Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY};
        final float[] max = {Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY};
        final float[] viewMin = min.clone(), viewMax = max.clone();

        void add(Vector3f v) {
            float[] coords = {v.x, v.y, v.z};
            float[] screen = {v.x, (float) ((v.x + v.z) / Math.sqrt(2)), v.z};
            for (int i = 0; i < coords.length; i++) {
                min[i] = Math.min(min[i], coords[i]);
                max[i] = Math.max(max[i], coords[i]);
                viewMin[i] = Math.min(viewMin[i], screen[i]);
                viewMax[i] = Math.max(viewMax[i], screen[i]);
            }
        }
    }
}
