/** What the agents say to each other, like coworkers. Short lines (they appear in speech bubbles), in Vietnamese. */
export type Rand = () => number;

const pick = <T,>(items: readonly T[], r: Rand): T => items[Math.floor(r() * items.length)] as T;

/** A bubble stays up this long. */
export const SPEECH_MS = 3400;

/** The agent handing work over says the first line; the one receiving it answers. */
export function handoffTalk(toName: string, r: Rand = Math.random): [string, string] {
  return [
    pick([`${toName} ơi, phần này nhờ bạn nhé!`, `${toName}, đến lượt bạn rồi!`, `Chuyển việc cho bạn nè ${toName}!`, `${toName} giúp mình phần này nha!`], r),
    pick(['Ok, để mình lo!', 'Nhận nha, cảm ơn bạn!', 'Yên tâm, mình làm ngay!', 'Được rồi, giao đây!'], r),
  ];
}

export const doneTalk = (r: Rand = Math.random): string => pick(['Xong phần mình rồi!', 'Hoàn thành nhé!', 'Xong rồi, nhẹ cả người!'], r);

export const congratsTalk = (name: string, r: Rand = Math.random): string =>
  pick([`Làm tốt lắm ${name}!`, `${name} giỏi quá!`, `Gọn đẹp đó ${name}!`], r);

export const errorTalk = (r: Rand = Math.random): string => pick(['Ôi, lỗi rồi!', 'Khoan, có gì đó sai sai...', 'Ui, bị lỗi mất rồi!'], r);

export const helpTalk = (name: string, r: Rand = Math.random): string =>
  pick([`${name} đừng lo, để mình xem cùng!`, `Để mình giúp ${name} nhé!`, `${name} ơi, gửi mình xem lỗi!`], r);

/** Small talk over coffee: a line and the answer to it. */
const CASUAL: ReadonlyArray<readonly [string, string]> = [
  ['Cà phê hôm nay ngon nhỉ?', 'Ừ, đang cần chút caffeine!'],
  ['Task vừa rồi mệt thật.', 'Ừ, nhưng xong đẹp mà!'],
  ['Cuối tuần bạn đi chơi đâu không?', 'Chắc ở nhà ngủ bù thôi!'],
  ['Nghỉ xíu rồi quay lại làm nhé?', 'Đồng ý, đừng để sếp đợi!'],
  ['Máy pha cà phê này xịn ghê.', 'Mình ghiền nó luôn rồi!'],
  ['Hôm nay trời đẹp ghê.', 'Ừ, mà mình toàn ngồi trong nhà!'],
  ['Bạn thấy code mình thế nào?', 'Gọn lắm, ổn áp!'],
  ['Chiều nay có họp không?', 'Hy vọng là không!'],
  ['Mai ăn trưa chung nhé?', 'Chốt luôn, mình chọn quán!'],
  ['Dạo này việc nhiều quá nhỉ.', 'Cố lên, sắp xong rồi!'],
];

export const casualTalk = (r: Rand = Math.random): [string, string] => {
  const [a, b] = pick(CASUAL, r);
  return [a, b];
};
